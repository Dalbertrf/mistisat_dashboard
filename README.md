# MISTISAT Ground Station

Estacion base local para el proyecto MISTISAT. Esta primera etapa entrega un backend FastAPI, un frontend React/TypeScript, WebSocket en tiempo real, SQLite, simulador de vuelo y adaptadores preparados para MAVLink RF y MQTT.

## Arquitectura general

MISTISAT esta separado en tres piezas principales:

1. **Firmware del satelite (`mistisat_v1`)**
   - Corre en el ESP32-S3 del CubeSat.
   - Lee sensores de vuelo: BNO055, BMP280, GPS, bateria y estados internos.
   - Ejecuta la maquina de estados de la mision.
   - Controla servo de despliegue y motores.
   - Publica telemetria compacta en JSON por RF y hacia la Raspberry Pi.
   - Recibe comandos JSON desde RF.

2. **Raspberry Pi (`raspberry/mistisat_pi_bridge.py`)**
   - Lee por UART la telemetria JSON que envia el ESP32.
   - Lee sensores ambientales AHT21 y ENS160 por I2C.
   - Fusiona la telemetria del ESP32 con datos ambientales de la Raspberry.
   - Publica esa telemetria fusionada por MQTT.
   - Devuelve al ESP32 un paquete JSON corto con ambiente y estado de Raspberry.
   - Registra telemetria local en JSONL y CSV.
   - Reporta si hay camara disponible con el campo `cam`, pero no envia imagenes por MQTT.

3. **Dashboard / estacion base (`mistisat_dashboard`)**
   - Backend FastAPI: recibe telemetria por RF serie y/o MQTT.
   - Frontend React: muestra telemetria, estado de mision, actuadores, comandos, mapa, sensores e imagen.
   - WebSocket: el backend empuja actualizaciones al navegador en tiempo real.
   - SQLite: guarda snapshots de telemetria, comandos, eventos e imagenes simuladas.

Flujo resumido:

```text
ESP32 firmware
  |-- RF JSON/MAVLink --> Dashboard backend --> WebSocket --> Dashboard frontend
  |-- UART JSON -------> Raspberry Pi bridge --> MQTT -----> Dashboard backend
  |<-- RF JSON comandos -- Dashboard backend <-- Dashboard frontend
  |<-- UART JSON ambiente -- Raspberry Pi bridge

Raspberry Pi camara HTTP
  |-- /latest image --> Dashboard frontend directamente
```

## Relacion entre firmware y dashboard

El firmware envia tramas JSON compactas. El backend acepta esas tramas por dos rutas:

- **RF serie** usando `backend/app/services/serial_mavlink.py`.
- **MQTT** usando `backend/app/services/mqtt_client.py`.

El backend expande nombres cortos a nombres completos. Por ejemplo:

| Campo firmware/RPi | Campo dashboard | Significado |
| --- | --- | --- |
| `v` | `vehicle_id` | ID del vehiculo |
| `b` | `boot_id` | ID de arranque |
| `q` | `sequence` | Secuencia de telemetria |
| `t` | `time_boot_ms` | Tiempo desde arranque |
| `r`, `p`, `y` | `roll_deg`, `pitch_deg`, `yaw_deg` | Actitud |
| `rr`, `pr`, `yr` | tasas angulares | Giroscopio |
| `ax`, `ay`, `az` | aceleracion | Acelerometro |
| `pa` | `pressure_pa` | Presion BMP280 |
| `ba` | `baro_altitude_relative_m` | Altitud barometrica relativa |
| `vs` | `vertical_speed_mps` | Velocidad vertical |
| `fs` | `flight_state` | Estado de mision |
| `arm` | `armed` | Mision armada |
| `sv`, `st` | `servo_angle_deg`, `servo_target_deg` | Servo actual/objetivo |
| `m1`..`m4` | `motor1_us`..`motor4_us` | PWM de motores |
| `pch` | `parachute_state` | Estado paracaidas |
| `ars` | `arms_state` | Estado brazos |
| `hf`, `ff` | `health_flags`, `failsafe_flags` | Salud/failsafe |

El dashboard no controla la maquina de estados directamente. Solo envia comandos. La decision final siempre ocurre en el firmware.

Ejemplos de comandos:

| Boton dashboard | Comando JSON | Efecto en firmware |
| --- | --- | --- |
| ARMAR | `{"cmd":"ARM"}` | Pasa de `SAFE` a `ARMED` si sensores/baro estan listos |
| DESARMAR | `{"cmd":"DISARM"}` | Vuelve a `SAFE`, apaga motores |
| LIBERAR PARACAIDAS | `{"cmd":"PARACHUTE_RELEASE"}` | Mueve servo y fuerza `PARACHUTE_DEPLOY` |
| ABRIR BRAZOS | `{"cmd":"ARMS_OPEN"}` | Mueve servo y fuerza `ARMS_DEPLOY` |
| CONTROL ON | `{"cmd":"CONTROL_ON"}` | Activa prueba independiente de control |
| SET PID | `{"cmd":"SET_PID_CONFIG", ...}` | Actualiza PID usado en prueba y descenso |
| SET DESCENT | `{"cmd":"SET_DESCENT_CONFIG", ...}` | Actualiza base, max motor y descenso asistido |
| SET TRIM | `{"cmd":"SET_TRIM_CONFIG", ...}` | Actualiza trims M1-M4 |
| SET SERVO POSITION | `{"cmd":"SET_SERVO_POSITION", ...}` | Mueve servo sin cambiar estado de mision |

## Maquina de estados del firmware

El flujo esperado del firmware es:

```text
SAFE
-> ARMED
-> ASCENT
-> FREE_FALL
-> PARACHUTE_DEPLOY
-> PARACHUTE_DESCENT
-> ARMS_DEPLOY
-> CONTROLLED_DESCENT
-> LANDED
```

Estados terminales o de seguridad:

```text
FAILSAFE
ABORT
```

Reglas importantes:

- En `SAFE`, `ARMED`, `ASCENT`, `FREE_FALL`, `PARACHUTE_DEPLOY`, `PARACHUTE_DESCENT` y `ARMS_DEPLOY`, los motores permanecen apagados.
- Los motores se activan automaticamente solo en `CONTROLLED_DESCENT`.
- `CONTROL_ON` es una prueba independiente; usa los mismos parametros de control que `CONTROLLED_DESCENT`.
- `SET_SERVO_POSITION` desde Settings no cambia el flujo de la maquina de estados.
- `PARACHUTE_RELEASE` y `ARMS_OPEN` desde el panel principal si cambian el estado.

## Relacion entre Raspberry Pi y firmware

La Raspberry Pi se comunica con el ESP32 por UART:

```text
ESP32 UART -> Raspberry Pi: JSON tipo "esp"
Raspberry Pi UART -> ESP32: JSON tipo "pi"
```

Configuracion en `raspberry/mistisat_pi_bridge.py`:

```python
UART_PORT = "/dev/serial0"
UART_BAUD = 115200
```

La Raspberry lee:

- AHT21: temperatura y humedad.
- ENS160: eCO2, TVOC y AQI.
- Estado de camara local: `camera_ok()`.

Luego envia al ESP32 algo como:

```json
{"type":"pi","tc":25.4,"hu":48.1,"co2":600,"tv":20,"aq":1,"ens":"NORMAL","ev":true,"cam":true,"rpi":true}
```

Y publica a MQTT la telemetria fusionada:

```text
ESP32 telemetry + Raspberry environment + esp/rpi/mqtt flags
```

## Relacion entre Raspberry Pi y MQTT

La Raspberry publica en:

```text
mistisat/telemetria
```

Y se suscribe a:

```text
mistisat/comandos
```

El dashboard, cuando `config/station_config.json` tiene MQTT habilitado, se conecta al broker y escucha el topico:

```text
{topic_base}/telemetria
```

Con la configuracion actual:

```json
"topic_base": "mistisat"
```

el backend escucha:

```text
mistisat/telemetria
```

Importante: MQTT transporta telemetria, estado de Raspberry y estado de camara (`cam`), pero no transporta la imagen completa.

## Como se muestra la imagen de la Raspberry en el dashboard

La imagen en vivo se muestra de forma separada a la telemetria.

En el frontend, el archivo `frontend/src/services/api.ts` define:

```ts
export const CAMERA_LATEST_URL =
  import.meta.env.VITE_CAMERA_LATEST_URL ?? "http://100.126.69.72:8080/latest";
```

Y `frontend/src/pages/DashboardPage.tsx` usa esa URL para refrescar la imagen cada 2 segundos:

```text
<img src="{CAMERA_LATEST_URL}?t=timestamp" />
```

Eso significa:

1. La Raspberry debe tener un servicio HTTP que entregue la ultima imagen en `/latest`.
2. El navegador del dashboard debe poder alcanzar esa IP/URL.
3. Si se usa Tailscale, la URL puede ser una IP Tailscale de la Raspberry.
4. El query `?t=...` evita que el navegador reutilice cache vieja.

Flujo de imagen actual:

```text
Camara Raspberry
  -> servicio HTTP en Raspberry, por ejemplo http://IP_RPI:8080/latest
  -> navegador del dashboard carga esa imagen directamente
```

No pasa por:

```text
Raspberry -> MQTT -> backend -> frontend
```

El backend tambien tiene un `ImageService`, pero en el estado actual se usa para registros/imagenes simuladas. Si la camara en vivo no responde, el frontend usa como fallback la ultima imagen registrada por el backend, si existe.

Para cambiar la URL de la camara sin tocar codigo:

```powershell
cd frontend
$env:VITE_CAMERA_LATEST_URL="http://IP_DE_LA_RPI:8080/latest"
npm run dev
```

En despliegue permanente conviene crear un `.env` local del frontend:

```text
VITE_CAMERA_LATEST_URL=http://IP_DE_LA_RPI:8080/latest
```

Ese archivo `.env` no se sube a GitHub.

## Puesta en marcha completa

1. Encender el ESP32 con el firmware `mistisat_v1`.
2. Encender la Raspberry Pi y ejecutar `raspberry/mistisat_pi_bridge.py`.
3. Verificar que la Raspberry recibe paquetes del ESP32 por UART.
4. Verificar que la Raspberry publica MQTT en `mistisat/telemetria`.
5. Iniciar el backend del dashboard.
6. Iniciar el frontend.
7. Verificar en el dashboard:
   - RF conectado si se usa COM8.
   - MQTT conectado si el broker esta accesible.
   - BNO/BMP/baro listos.
   - Imagen en vivo desde la URL de camara.
8. Presionar ARMAR solo cuando `Preparado ARM` indique `LISTO`.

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
