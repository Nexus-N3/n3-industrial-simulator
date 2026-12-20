import asyncio
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StrictBool

from industrial_simulator.runtime import LifecycleError, SimulationManager
from industrial_simulator.acquisition.remote import RemoteSettings

STATIC = Path(__file__).parent / 'static'


class Action(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['start', 'pause', 'stop', 'reset']


class Enabled(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled: StrictBool


class Selection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str


def create_app(config_path=None, simulation_root=None):
    source = os.getenv('MEASUREMENT_SOURCE', 'local')
    if source not in ('local', 'remote-modbus'):
        raise ValueError('MEASUREMENT_SOURCE must be local or remote-modbus')
    remote = None
    if source == 'remote-modbus':
        if not (config_path or os.getenv('SIMULATION_PATH')):
            raise ValueError('Remote mode requires an explicit SIMULATION_PATH')
        remote = RemoteSettings(host=os.getenv('REMOTE_MODBUS_HOST', ''),
            port=int(os.getenv('REMOTE_MODBUS_PORT', '5020')),
            interval=float(os.getenv('REMOTE_POLL_INTERVAL', '1')),
            stale_after=float(os.getenv('REMOTE_STALE_AFTER', '5')))
    configured_root = simulation_root or os.getenv('SIMULATION_ROOT')
    root = Path(configured_root or 'simulations').resolve()
    default = root / 'installations/chiller-modbus/simulation.yaml'
    if not default.is_file():
        default = root / 'chiller/simulation.yaml'
    initial = Path(config_path or os.getenv('SIMULATION_PATH', str(default))).resolve()
    # Preserve the existing explicit single-file invocation outside the default tree.
    if not configured_root and not initial.is_relative_to(root):
        root = initial.parent
    overrides = {key: os.environ[env] for key, env in [
        ('host', 'MODBUS_HOST'), ('port', 'MODBUS_PORT'), ('unit_id', 'MODBUS_UNIT_ID')]
        if env in os.environ}
    for key in ('port', 'unit_id'):
        if key in overrides:
            try:
                overrides[key] = int(overrides[key])
            except ValueError:
                pass  # Strict validation reports the invalid override in host status.
    manager = SimulationManager(root, initial, overrides=overrides,
                                bind_host=os.getenv('INTERFACE_BIND_HOST'), remote=remote)

    @asynccontextmanager
    async def lifespan(app):
        try:
            await manager.initialize()
            yield
        finally:
            await manager.shutdown()

    app = FastAPI(title='Nexus N3 Industrial Simulator', lifespan=lifespan)
    app.state.manager = manager

    def legacy_state_aliases():
        # Compatibility inspection only; all routes use the manager's active runtime.
        runtime = manager.active or manager.initial
        if runtime:
            app.state.engine = getattr(runtime, 'engine', None)
            app.state.interface = runtime.interface
            app.state.task = runtime.task
    manager.on_change = legacy_state_aliases
    legacy_state_aliases()
    app.mount('/static', StaticFiles(directory=STATIC), name='static')

    @app.exception_handler(LifecycleError)
    async def lifecycle_error(request: Request, exc: LifecycleError):
        return JSONResponse({'detail': str(exc), 'state': manager.state()}, status_code=exc.status_code)

    def expected_generation(if_match):
        if if_match is None:
            return None  # Legacy callers act on the generation current at request receipt.
        try:
            return int(if_match.strip('"'))
        except ValueError as exc:
            raise HTTPException(422, 'If-Match must contain an integer runtime generation') from exc

    @app.get('/')
    async def index():
        return FileResponse(STATIC / 'index.html')

    @app.get('/api/simulations')
    async def catalogue():
        return JSONResponse(manager.catalogue_snapshot(), headers={'Cache-Control': 'no-store'})

    @app.post('/api/simulations/refresh')
    async def refresh():
        manager.catalogue.refresh()
        return manager.catalogue_snapshot()

    @app.post('/api/simulations/select')
    async def select(selection: Selection, if_match: Annotated[str | None, Header()] = None):
        return await manager.select(selection.id, expected_generation(if_match))

    @app.get('/api/config')
    async def definition(generation: int | None = None):
        return JSONResponse(manager.definition(generation), headers={'Cache-Control': 'no-store'})

    @app.get('/api/state')
    async def snapshot():
        return JSONResponse(manager.state(), headers={'Cache-Control': 'no-store'})

    @app.get('/health')
    async def health():
        healthy = manager.healthy
        status = ('ok' if healthy else manager.state().get('acquisition', {}).get('status', manager.phase))
        return JSONResponse({'status': status}, status_code=200 if healthy else 503)

    @app.post('/api/simulation')
    async def simulation(action: Action, if_match: Annotated[str | None, Header()] = None):
        return await manager.action(action.action, expected_generation(if_match))

    @app.post('/api/controls')
    async def controls(changes: dict, if_match: Annotated[str | None, Header()] = None):
        return await manager.controls(changes, expected_generation(if_match))

    @app.post('/api/modbus')
    async def modbus(request: Enabled, if_match: Annotated[str | None, Header()] = None):
        return await manager.modbus(request.enabled, expected_generation(if_match))

    @app.post('/api/interfaces/{identity}')
    async def interface(identity: str, request: Enabled, if_match: Annotated[str | None, Header()] = None):
        return await manager.set_interface(identity, request.enabled, expected_generation(if_match))

    @app.get('/api/visualisation')
    async def visualisation(generation: int | None = None):
        manager.check_generation(generation)
        if manager.active is None or manager.active.prepared.svg is None:
            raise HTTPException(404, 'No custom schematic')
        return Response(manager.active.prepared.svg, media_type='image/svg+xml',
                        headers={'Cache-Control': 'no-store'})

    @app.websocket('/ws')
    async def websocket(ws: WebSocket):
        await ws.accept()

        async def receive():
            while True:
                await ws.receive_text()
        listener = asyncio.create_task(receive())
        try:
            while not listener.done():
                await asyncio.wait_for(ws.send_json(manager.state()), timeout=3)
                await asyncio.sleep(0.2)
        except (WebSocketDisconnect, RuntimeError, asyncio.TimeoutError):
            pass
        finally:
            listener.cancel()
            with suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
                await listener
    return app
