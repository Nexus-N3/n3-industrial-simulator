import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import os
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StrictBool
from industrial_simulator.configuration import load
from industrial_simulator.engine import Engine
from industrial_simulator.protocols.modbus import ModbusInterface

STATIC = Path(__file__).parent / 'static'

class Action(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['start', 'pause', 'reset']

class Enabled(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled: StrictBool

def create_app(config_path=None):
    path = Path(config_path or os.getenv('SIMULATION_PATH', 'simulations/chiller/simulation.yaml')).resolve()
    config = load(path)
    updates = {k: os.environ[e] for k, e in [('host','MODBUS_HOST'), ('port','MODBUS_PORT'), ('unit_id','MODBUS_UNIT_ID')] if e in os.environ}
    for key in ('port', 'unit_id'):
        if key in updates: updates[key] = int(updates[key])
    config.modbus = type(config.modbus).model_validate({**config.modbus.model_dump(), **updates})
    engine = Engine(config)
    interface = ModbusInterface(engine)

    @asynccontextmanager
    async def lifespan(app):
        task = None
        try:
            await interface.set_enabled(config.modbus.enabled)
            task = asyncio.create_task(engine.run(), name='simulation')
            app.state.task = task
            logging.getLogger(__name__).info('Simulation %s started; seed=%s', config.id, config.seed)
            yield
        finally:
            try:
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError): await task
            finally:
                await interface.set_enabled(False)

    app = FastAPI(title='Nexus N3 Industrial Simulator', lifespan=lifespan)
    app.state.engine = engine
    app.state.interface = interface
    app.mount('/static', StaticFiles(directory=STATIC), name='static')

    def state():
        return {**engine.snapshot(), 'modbus': interface.status()}

    @app.get('/')
    async def index(): return FileResponse(STATIC / 'index.html')

    @app.get('/api/config')
    async def definition(): return config.model_dump()

    @app.get('/api/state')
    async def snapshot(): return state()

    @app.get('/health')
    async def health():
        task = getattr(app.state, 'task', None)
        healthy = task is not None and not task.done()
        return Response(content='{"status":"'+('ok' if healthy else 'failed')+'"}', media_type='application/json', status_code=200 if healthy else 503)

    @app.post('/api/simulation')
    async def simulation(action: Action):
        if action.action == 'reset': engine.reset()
        else: engine.running = action.action == 'start'
        return state()

    @app.post('/api/controls')
    async def controls(changes: dict):
        try: engine.set_controls(changes)
        except ValueError as exc: raise HTTPException(422, str(exc)) from exc
        return state()

    @app.post('/api/modbus')
    async def modbus(request: Enabled):
        try: await interface.set_enabled(request.enabled)
        except (OSError, RuntimeError) as exc: raise HTTPException(503, str(exc)) from exc
        return state()

    @app.get('/api/visualisation')
    async def visualisation():
        if not config.visualisation.svg: raise HTTPException(404, 'No custom schematic')
        return FileResponse(path.parent / config.visualisation.svg, media_type='image/svg+xml')

    @app.websocket('/ws')
    async def websocket(ws: WebSocket):
        await ws.accept()
        async def receive():
            while True: await ws.receive_text()
        listener = asyncio.create_task(receive())
        try:
            while not listener.done():
                await asyncio.wait_for(ws.send_json(state()), timeout=3)
                await asyncio.sleep(0.2)
        except (WebSocketDisconnect, RuntimeError, asyncio.TimeoutError): pass
        finally:
            listener.cancel()
            with suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError): await listener
    return app
