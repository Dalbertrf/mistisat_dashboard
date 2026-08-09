# MISTISAT Ground Station

Estacion base local para el proyecto MISTISAT. Esta primera etapa entrega un backend FastAPI, un frontend React/TypeScript, WebSocket en tiempo real, SQLite, simulador de vuelo y adaptadores preparados para MAVLink RF y MQTT.

## Estructura

- `backend/app/main.py`: aplicacion FastAPI, WebSocket y ciclo del simulador.
- `backend/app/services/telemetry_merger.py`: fusion y deduplicacion por `(vehicle_id, boot_id, sequence)`.
- `backend/app/services/simulator.py`: perfil simulado de ascenso, caida libre, paracaidas, brazos, descenso controlado y aterrizaje.
- `backend/app/services/serial_mavlink.py`: adaptador preparado para SiK/MAVLink.
- `backend/app/services/mqtt_client.py`: adaptador preparado para MQTT.
- `frontend/src/pages/DashboardPage.tsx`: dashboard principal.
- `frontend/src/pages/SettingsPage.tsx`: configuracion local editable.
- `config/station_config.json`: se crea al iniciar el backend.
- `data/mistisat.db`: base SQLite local.

## Ejecutar backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Endpoints principales:

- `GET /api/health`
- `GET /api/config`
- `PUT /api/config`
- `GET /api/telemetry/latest`
- `GET /api/telemetry/history`
- `GET /api/events`
- `GET /api/images`
- `POST /api/commands`
- `GET /api/links`
- `WS /ws/telemetry`

## Ejecutar frontend

```powershell
cd frontend
npm install
npm run dev
```

Abrir `http://127.0.0.1:5173`.

## Pruebas backend

```powershell
cd backend
pytest
```

## Estado de la etapa 1

Incluido:

- Dashboard oscuro de alta densidad con datos simulados.
- Modelo 3D simple del CubeSat y orientacion en tiempo real.
- Mapa simulado con trayectoria, heading y marcadores.
- Paneles de GPS, bateria, ambiente, enlaces, actuadores, comandos, eventos e imagenes.
- Pagina Settings con secciones General, RF, MQTT, Servo, Motores, Bateria, Seguridad y Simulacion.
- Comandos criticos con palabra de confirmacion y ACK simulado.
- SQLite con tablas iniciales para telemetria, eventos, comandos e imagenes.
- Adaptadores vacios para MAVLink serie y MQTT real.

Siguiente etapa recomendada:

- Conectar `SerialMavlinkReceiver` con `pymavlink`.
- Conectar `MqttTelemetryClient` con `paho-mqtt`.
- Persistir JSONL por mision en `missions/{mission_id}`.
- Reemplazar mapa simulado por Leaflet/OpenStreetMap con fallback offline.
