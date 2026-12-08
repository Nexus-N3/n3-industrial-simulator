import logging
import os
import uvicorn

def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    uvicorn.run('industrial_simulator.web.app:create_app', factory=True,
                host=os.getenv('WEB_HOST', '127.0.0.1'), port=int(os.getenv('WEB_PORT', '8000')), workers=1)

if __name__ == '__main__': main()
