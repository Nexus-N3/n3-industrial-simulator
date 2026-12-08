# Dependencies and licences

Direct dependencies are deliberately pinned to a compatible, tested stable set, rather than automatically following latest releases. Full transitive pins are in the two lock files. This project has no database, broker, industrial modelling framework or frontend framework.

| Dependency | Pinned version | Licence | Purpose |
| --- | --- | --- | --- |
| Python | 3.11+; container 3.12.12 | PSF | Runtime, asyncio, numerical and binary operations |
| PyModbus | 3.11.4 | BSD-3-Clause | Real TCP server and independent test clients |
| FastAPI | 0.121.3 | MIT | HTTP, WebSockets and lifecycle |
| Pydantic | 2.12.4 | MIT | Strict startup validation |
| PyYAML | 6.0.3 | MIT | Safe YAML parsing |
| Uvicorn | 0.38.0 | BSD-3-Clause | ASGI server |
| websockets | 15.0.1 | BSD-3-Clause | WebSocket transport |
| Chart.js | 4.5.1 | MIT | Vendored browser charts |
| Pytest | 8.4.2 | MIT | Unit and integration testing |
| pytest-asyncio | 1.3.0 | Apache-2.0 | Async test lifecycle |
| HTTPX | 0.28.1 | BSD-3-Clause | FastAPI TestClient transport |
| setuptools | 80.9.0 | MIT | Package build |

Python package licence metadata was inspected from the installed distributions. The vendored Chart.js file preserves its copyright banner; its full [upstream MIT licence](../src/industrial_simulator/web/static/CHARTJS-LICENSE.md) is included. Python distributions retain their own licences in installed package metadata; container base-image OS packages have their respective licences. No project-wide licence was selected on behalf of the repository owner.

Upstream references: [PyModbus 3.11.4 server APIs](https://pymodbus.readthedocs.io/en/v3.11.4/source/server.html), [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/), [Chart.js 4.5.1 distribution](https://www.jsdelivr.com/package/npm/chart.js?version=4.5.1).
