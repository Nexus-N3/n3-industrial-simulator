# Dependencies and licences

Direct dependencies are deliberately pinned to a compatible, tested stable set, rather than automatically following latest releases. Full transitive pins are in the two lock files. This project has no database, broker, industrial modelling framework or frontend framework.

| Dependency | Pinned version | Licence | Purpose |
| --- | --- | --- | --- |
| Python | 3.11+; container 3.12.12 | PSF | Runtime, asyncio, numerical and binary operations |
| PyModbus | 3.11.4 | BSD-3-Clause | Real TCP/RTU servers and independent clients |
| asyncua | 1.1.8 | LGPLv3-or-later | In-memory OPC UA server, external clients/subscriptions |
| pyserial | 3.5 | BSD | Genuine serial transport for PyModbus |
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

Python package licence metadata was inspected from the installed distributions. The vendored Chart.js file preserves its copyright banner; its full [upstream MIT licence](../src/industrial_simulator/web/static/CHARTJS-LICENSE.md) is included. Python distributions retain their own licences in installed package metadata; container base-image OS packages have their respective licences. The repository already includes an Apache-2.0 LICENSE for its original code. Dependency licences remain separate; asyncua and its notices/licence must be retained under their own terms.

Upstream references: [PyModbus 3.11.4 server APIs](https://pymodbus.readthedocs.io/en/v3.11.4/source/server.html), [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/), [Chart.js 4.5.1 distribution](https://www.jsdelivr.com/package/npm/chart.js?version=4.5.1).

asyncua 1.1.8 was chosen as a compatible stable release and tested on the existing
Python 3.12 environment. It imports `aiosqlite` as an upstream dependency, but the
server uses `init()` without a shelf file and configures no history/persistence.
No database is opened or required by this application. Other new transitive pins
include aiosqlite (MIT), aiofiles (Apache-2.0), cryptography (Apache-2.0 OR BSD-3-Clause), pyOpenSSL
(Apache-2.0), python-dateutil (BSD-3-Clause), pytz (MIT), sortedcontainers
(Apache-2.0), cffi (MIT-0), pycparser (BSD-3-Clause) and tzdata (Apache-2.0).
The installed distributions retain licence files. Review LGPLv3-or-later compliance
when redistributing modified asyncua or bundled products; this implementation uses
the library as a separate installed dependency and does not change its source.

Release/licence reference: [asyncua 1.1.8](https://pypi.org/project/asyncua/1.1.8/).
The pinned PyModbus serial topology was verified rather than upgraded based solely
on newer documentation. No pyserial-asyncio dependency is needed: the pinned
PyModbus transport uses pyserial directly.

Both lock files also pin `wait-for2==0.3.2; python_version < "3.12"`, matching
asyncua 1.1.8's conditional dependency metadata. It is inactive on the tested Python
3.12 runtime/container. Python 3.11 remains advertised as supported, but execution
on 3.11 was not verified in the corrections environment because that interpreter
was unavailable; adding the marker is not a claim of execution coverage.
