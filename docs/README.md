# Home Assistant Documentation

Document hardware-specific pairing, Google Home setup, Assist voice pipelines, notification
delivery, backups, and recovery procedures here as they are established.

## macOS ZBT-2 development setup

Docker Desktop on macOS cannot directly pass the ZBT-2's CDC-ACM serial interface into a
container. For development, run `scripts/zbt2-serial-bridge.py` on the Mac. It exposes the Mac
serial device through RFC2217 at `rfc2217://host.docker.internal:6638`.

Start it from the repository root:

```bash
uv run scripts/zbt2-serial-bridge.py
```

To keep it running and restart it automatically on macOS:

```bash
scripts/install-zbt2-launch-agent.sh
```

The LaunchAgent writes logs to `/tmp/home-sweet-home-zbt2-bridge.log`. The ZBT-2 must be connected
before or after login; the bridge retries through `launchd` when the serial device is unavailable.

The bridge uses 460800 baud and RTS/CTS hardware flow control, matching the ZBT-2 Zigbee firmware.
It binds to localhost and supports one Home Assistant connection at a time. Keep the process
running while ZHA is using the coordinator. Set `ZBT2_SERIAL_PORT` or pass `--serial-port` if more
than one USB serial device is connected.

In the ZHA setup flow, use the bridge URL as the serial device path. Select the Silicon Labs EZSP
radio type, 460800 baud, and hardware flow control if those fields are shown.

## Phone notifications

The household phone notify services are grouped as `notify.notifiable_phones` in
`configuration.yaml`:

- `notify.mobile_app_rodrigo_s_phone` — Rodrigo's Phone
- `notify.mobile_app_hsh` — HSH device, renamed **Isabel's Phone** in Home Assistant (the notify
  service slug keeps the original `hsh` name)

Automations and scripts call `notify.notifiable_phones` for all phone notifications, preserving
per-device `data` such as tags, groups, images, and actionable buttons. To add another phone, append
its mobile app notify action to the `services` list in `configuration.yaml`.

Home Assistant labels can target `notify.*` entities via `notify.send_message`, but that action only
accepts a title and message; it cannot carry the image/tag/action data used by these notifications.
Use the notify group for rich mobile alerts.

Printer completion alerts go to `notify.mobile_app_rodrigo_s_phone` and
`notify.mobile_app_television` when the P1S `print_status` sensor reaches `finish` or `failed`.
The television notification uses `continue_on_error` so a TV delivery failure does not block the
phone alert.

## Connected Zigbee devices

### Living Room climate sensor

- Device: SONOFF `SNZB-02D`
- Home Assistant name: `Living Room Climate Sensor`
- Integration: ZHA through the Home Assistant Connect ZBT-2
- Entities: `sensor.living_room_climate_sensor_temperature`,
  `sensor.living_room_climate_sensor_humidity`, and
  `sensor.living_room_climate_sensor_battery`

### Living Room window status

- Device: SONOFF `SNZB-04PR2`
- Home Assistant name: `Window Status`
- Area: `Living Room`
- Integration: ZHA through the Home Assistant Connect ZBT-2
- Opening entity: `binary_sensor.main_area_window_status`
- Battery entity: `sensor.main_area_window_status_battery`
- Dashboard: Home Assistant UI-managed `Security`

The Security dashboard is managed through Home Assistant's UI and is not represented as committed
YAML in this repository. Keep its entity dependencies documented here and include the dashboard in
Home Assistant backups.

## Main area camera

- Device: TP-Link Tapo `C225` (`Small Brother (Camera)`)
- Integration: built-in `tplink`
- Live view camera: `camera.main_area_small_brother_camera_live_view`
- Privacy/power switch: `switch.main_area_small_brother_camera` (the camera is off by default)
- Pan/tilt buttons: `button.main_area_small_brother_camera_pan_left`,
  `button.main_area_small_brother_camera_pan_right`,
  `button.main_area_small_brother_camera_tilt_up`,
  `button.main_area_small_brother_camera_tilt_down`
- Pan/tilt button step size: `number.main_area_small_brother_camera_pan_degrees` (default 30),
  `number.main_area_small_brother_camera_tilt_degrees` (default 10). These are not absolute
  positions; they control how far each directional button press moves the camera.
- Detection switches: `switch.main_area_small_brother_camera_motion_detection`,
  `switch.main_area_small_brother_camera_person_detection`,
  `switch.main_area_small_brother_camera_baby_cry_detection`,
  `switch.main_area_small_brother_camera_tamper_detection`
- Other switch: `switch.main_area_small_brother_camera_led`

### Snapshot TCP workaround

The TP-Link integration asks `ha-ffmpeg` for still images, and FFmpeg defaults to RTSP over UDP. The
C225 only returns reliably over TCP, so camera stills timed out with repeated `Timeout reading
image` warnings. `scripts/ffmpeg-tcp.py` wraps `/usr/bin/ffmpeg`, inserting `-rtsp_transport tcp`
before RTSP inputs; `configuration.yaml` sets `ffmpeg: ffmpeg_bin` to the wrapper. The image seeds
it to `/config/scripts/ffmpeg-tcp.py` and the seed overwrites it on each pod start; it fixes the
camera entity/UI still path.
Live streams and `camera.record` already prefer TCP through Home Assistant's stream component.

The TP-Link entity also caches its still image for five minutes, which is too stale for a motion
alert. `scripts/camera-snapshot.py` (seeded to `/config/scripts/camera-snapshot.py`) bypasses that
cache: `shell_command.snapshot_movement_camera` runs it to capture a fresh JPEG over TCP directly
from the RTSP URL stored in `secrets.yaml` and
write `/config/www/camera/movement-latest.jpg`. It deletes the previous file before capturing and
exits non-zero on failure so a failed capture cannot surface an older movement image.

### Motion automation

`movement-detection` still triggers only when `binary_sensor.movement_sensor_occupancy` turns on
and nobody is in `zone.home`. It sends three separate alert stages to both phones and as persistent
notifications, each with its own tag/ID so the later stages do not replace the immediate alert
(`movement_detection_alert`, `movement_detection_snapshot`, `movement_detection_recording`):

1. Sends an immediate mobile notification to both phones and a persistent notification.
2. If the camera is off, turns on `switch.main_area_small_brother_camera`, waits for it to come up,
   and waits one second before requesting the preset move (the preset helper retries while the
   camera wakes).
3. Moves the camera to the saved firmware PTZ preset `motion` with
   `shell_command.camera_goto_motion_preset`, then waits two seconds for the motor to settle. This
   replaces any position left by previous manual panning. If the preset is missing or the move
   fails, the automation continues with the camera's current view.
4. Runs `shell_command.snapshot_movement_camera` to save a fresh still to
   `/config/www/camera/movement-latest.jpg`, then updates the persistent notification with the image
   and sends a follow-up mobile notification with the image. If the snapshot fails, the persistent
   and mobile notifications report the failure instead of showing a stale image.
5. Records a 30-second clip to `/config/media/camera/movement-<timestamp>.mp4`.
6. Checks with `shell_command.camera_recording_exists` that the clip exists and is non-empty, then
   sends a final mobile and persistent notification confirming the recording persisted (or reporting
   that it could not be confirmed).
7. Turns the camera off again if it was off before the automation started. If it was already on,
   it is left on.

If the camera does not come up within 15 seconds, the automation sends a failure notification and
skips the snapshot and recording. Camera notification failures use `continue_on_error` so a push or
recording failure does not leave the privacy switch on.

Repeated motion alerts have a 5-minute cooldown. Previous movement persistent notifications are
dismissed when a new alert starts, when someone arrives home, and when Home Assistant starts. If
Home Assistant restarts during a run, `movement-detection-cleanup` turns the camera back off and
clears the active flag.

### Window and away alerts

`script.window_open_targets` discovers window sensors by `device_class: window` and returns either
all open windows or only unacknowledged windows open for at least an hour. The reminder, response,
close, rain, and away automations use it instead of duplicating entity lists. `window-open-reminder`
also re-checks on Home Assistant start, and `window-open-rain-alert` re-evaluates when a window opens
or Home Assistant starts. The away-window automation is `automation.door_open` with alias
`windows-open-when-leaving`; it alerts on leaving or when a window opens while nobody is home, uses
the same actionable notifications, and clears `windows_open_away` once all windows close.

### Vacuum scripts

The per-room vacuum scripts call `script.clean_regions`, which owns the map ID, map version, and
region parameters. Change `pmap_id` or `user_pmapv_id` in one place when the Roomba map changes.

### Automation and script organization

Automations and scripts are grouped with Home Assistant categories and tagged with labels. Automation
categories: `automated-lights`, `christmas`, `home-security`, `window-open-reminder`, `printer`,
`climate`, and legacy `server-charge`. Script categories: `oscar-vacuum`, `reports`,
`windows-status-interaction`, `printer`, `climate`, and `whole-home`. Labels include
`automated-lights`, `automated-security`, `security-open-close`, `clean-vacuum`, `report-generation`,
`printer`, `climate`, and `whole-home`. YAML automations use entity-registry icons, while scripts keep
their icons in `scripts.yaml`. Categories, labels, and icons are stored in `.storage` and preserved by
backups and state bundles.

### Whole-home off and nightly reports

`script.turn_everything_off` turns off the four ACs, the entrance/corner lights, the printer chamber
light, and the camera privacy switch. Each step has `continue_on_error` so one unavailable device
does not stop the rest.

`script.bath_time_winter` sets `climate.bedroom_ac_bedroom` to 24°C in `heat` mode and starts
`timer.bath_time_winter` for one hour. Running the script again cancels and restarts the timer, so
the hour starts over. `bath-time-winter-off` turns the bedroom AC off when the timer finishes.

`printer-light-on-print-start` turns on the chamber light when `print_status` transitions to
`running` from anything other than `running` or `pause` (so resuming a paused print does not trigger
it).

When a print finishes or fails, `printer-print-finished` sets `input_boolean.printer_bed_needs_clear`,
starts `timer.printer_bed_reminder`, and adds a **Bed cleared** action to Rodrigo's notification.
`printer-bed-reminder` asks again every 30 minutes during daytime until the bed is marked clear or a
new print starts. Tapping **Bed cleared** or running `script.printer_bed_cleared` clears the flag,
cancels reminders, clears the notifications, and turns off the chamber light when the printer is not
actively printing. `binary_sensor.printer_ready_for_next_print` reports readiness from printer status,
errors, and the bed-clear flag.

`script.nightly_report` returns `report` and `emoji`. The emoji is `⚠️` when a window, door, light, or
climate entity is unavailable, `🪟` when a window or door is open, `💡` when lights or climate are on,
and `🏠` when everything is closed and off. `script.publish_nightly_report` uses that emoji in its
default title unless a custom title is passed.

`secrets.yaml` on the PVC contains the private values used by the camera automation and notifications:

```yaml
ha_base_url: https://home-assistant.<tailnet>.ts.net
camera_rtsp_url: rtsp://<camera-user>:<camera-password>@<camera-ip>:554/stream1
```

Create `/config/secrets.yaml` on the PVC (mode `0600`); never commit it. Include it in the state
bundle. The real tailnet hostname and camera credentials are never stored in this repository.
`ha_base_url` is exposed to templates through the `sensor.ha_base_url` template sensor in
`configuration.yaml`; do not use `!secret` directly in `automations.yaml`, because the Home
Assistant automation editor does not support secrets and returns a 500 when loading the file.

### PTZ motion preset

The camera has no absolute pan/tilt position entities in Home Assistant, so the automation uses a
firmware preset named `motion`. `scripts/camera-preset.py` (seeded to
`/config/scripts/camera-preset.py`) manages it through `kasa` using the TP-Link integration's stored
config entry; it stores no extra credentials in tracked YAML.

To save the current camera view as the motion target:

1. Turn on the camera and pan/tilt it by hand (or from the Camera dashboard) to the desired view.
2. Open **Developer Tools → Actions**, choose `shell_command.camera_save_motion_preset`, and run it
   while the camera is on.
3. Optionally test `shell_command.camera_goto_motion_preset`: move the camera elsewhere, run it, and
   confirm the camera returns to the saved view.

The preset lives on the camera firmware, not in Git. Saving it again overwrites the `motion` preset;
if the camera is factory-reset, recreate it.

### Recordings and retention

- Camera media lives on the PVC at `/config/media/camera`; `media_dirs` maps it to Media Browser
  (`My media` → `camera`).
- `camera-recording-cleanup` runs daily at `03:30` and deletes `movement-*.mp4` files older than
  7 days via `shell_command.prune_camera_recordings`.
- The image excludes `config/media`; Dockerfile creates the empty `/config-seed/media/camera` and
  `/config-seed/www/camera` directories so the seed initializes them on a fresh PVC.
- State bundles include `media/` by default, so recordings enlarge them; use `--no-media` when a
  smaller bundle is acceptable.
- `movement-latest.jpg` is overwritten on each alert and is not separately retained.

### Camera dashboard view

The Security dashboard remains UI-managed storage-mode (`.storage/lovelace.dashboard_security`) and
is covered by Home Assistant backups and state bundles, not Git. To add the live/pan view:

1. Open the **Security** dashboard in the Home Assistant UI.
2. Open the three-dot menu and choose **Edit dashboard** → **Raw configuration editor**.
3. Add the view from `docs/camera-dashboard-view.yaml` under `views:` (before or after the existing
   view), keeping the existing views intact.
4. Save and open the **Camera** tab. The camera power switch must be on for the live view to load.

`scripts/pull-config.sh` does not pull storage-mode dashboards; keep the dashboard in backups and
state bundles.

## Development remote access

The current development host is a macOS machine running Home Assistant Container through Docker
Desktop. Tailscale is installed on the Mac and on the household phones.

### Current access path

- Home Assistant is published on host port `8123`.
- Tailscale reaches the Mac host; Docker Desktop forwards port `8123` to Home Assistant.
- Access uses the Mac's Tailscale IP or MagicDNS hostname with the `http://` scheme and port `8123`.
- Tailscale Serve is not currently configured.
- HTTPS is intentionally deferred until the permanent server is deployed.

Do not commit the Tailscale IP, tailnet name, account details, auth keys, or phone identifiers.
Retrieve the current address with `tailscale ip -4` or from the Tailscale admin console.

### Supported network changes

The Mac can move between the household phones' hotspots and later home Wi-Fi. The remote URL stays
the same while the Mac is online on Tailscale. If the Mac has no internet connection, remote access
is unavailable, but local Home Assistant, Zigbee, and automations continue to operate.

Both Tailscale and Home Assistant authentication are required. Each household member should use a
separate Home Assistant account; do not share credentials.

### Permanent server plan

When Home Assistant moves to the always-on Linux server:

1. Install Tailscale as a host background service.
2. Restore Home Assistant from the tested backup.
3. Attach the ZBT-2 directly to the Linux host and replace the macOS serial bridge with a stable
   `/dev/serial/by-id/...` mapping.
4. Reconnect the phones to the server's Tailscale hostname.
5. Configure Tailscale Serve HTTPS only after choosing a neutral server hostname.
6. In Home Assistant, configure the HTTP reverse-proxy trust settings for the final Serve proxy.

Enabling Tailscale HTTPS publishes the server and tailnet names in Certificate Transparency logs.
Review those names before enabling certificates. Tailscale is an intentional cloud dependency for
coordination and remote access; Zigbee control remains local.

## Third-party integrations

Custom integrations can come from two places:

- **Tracked in this repository** under `config/custom_components/<domain>/`. The cluster seed installs
  them on pod start, so they are versioned with the image and reproducible after a PVC rebuild. Update
  them by replacing the files here and rebuilding; the seed overwrites any Marketplace copy.
- **Settings → Marketplace** (the built-in replacement for HACS). Installs are written to `/config`
  on the PVC. They survive pod restarts but are not tracked here and are lost if the PVC is rebuilt.

Prefer the Marketplace for quick, non-critical additions. Vendor an integration when its exact version
matters or losing it would be disruptive. Vendoring is optional; it is not required for each
Marketplace component.

ConnectLife is vendored at `config/custom_components/connectlife/` (v1.5.0) and is configured under
**Settings → Devices & services → Add integration → ConnectLife**.

Bambu Lab is vendored at `config/custom_components/bambu_lab/` (v3.0.2) and is configured under
**Settings → Devices & services → Bambu Lab** in Bambu Cloud mode. Its `MQTT Encryption Enabled`
repair is ignored because cloud mode keeps Bambu Handy working while newer firmware restricts
third-party controls. The AMS and External Spool devices belong to Office Isabel, while unused
diagnostic and metadata entities are disabled to keep room views clean. The Tech Savy dashboard has
storage-mode **Printer** and **Vacuum** views; keep them in backups and state bundles.

## Home Sweet Home Agent conversation adapter

Assist text and voice requests use the tracked custom integration at
`config/custom_components/home_sweet_home_agent/` as their conversation agent. The integration is a
thin HTTP adapter over the agent's private in-cluster service; it does not connect to module MCP
servers, call an LLM, or implement prompt or tool policy.

### Create the dedicated caller token

Run this in the `home-sweet-home-agent` repository, not in this repository:

```bash
pnpm token:generate -- --caller-id home-assistant --permissions read,write
```

The command prints a plaintext token and its SHA-256 hash entry. Only the hash map belongs in the
cluster `agent-auth` Secret (the `AGENT_AUTH_TOKENS` value expected by the agent). Never commit the
plaintext token, and do not place it in `secrets.yaml`, tracked YAML, image layers, or logs.

Rotate the previously shared token when introducing the dedicated Home Assistant caller. After the
rotated Secret is applied, restart or roll out the agent and confirm it is healthy.

### Configure the integration

1. Rebuild and publish the Home Assistant image. The existing `COPY config/ /config-seed/` includes
   the custom component, so no Dockerfile change is needed. Let Flux reconcile the new image tag and
   restart the Home Assistant pod so the seed refreshes `/config`; `.storage` and databases on the
   PVC are preserved.
2. In Home Assistant, open **Settings → Devices & services → Add integration**.
3. Select **Home Sweet Home Agent**.
4. Enter the private agent URL `http://agent.agent.svc.cluster.local:3400` and the plaintext token
   from the previous step.
5. Submit. Setup checks `GET /healthz` and reports `cannot_connect`, `invalid_auth`, or `timeout`
   for invalid configurations.

The token is stored only in the config entry in `.storage`, which is backed by the PVC. It is not
written to tracked YAML and must not be added to the repository. Because the agent's probes are
unauthenticated, a successful setup proves reachability and best-effort authorization; a revoked or
rotated token is reported as a spoken credential error on the next conversation request.

### Select the Assist conversation agent

1. Open **Settings → Voice assistants**.
2. Edit the default Assist pipeline.
3. Set **Conversation agent** to **Home Sweet Home Agent**.
4. Save, then test through the Home Assistant chat and a voice satellite.

The pipeline selection is stored in `.storage` on the PVC, not in tracked YAML. Include it in
backups and re-select the agent after a restore if the stored selection is missing.

### Behavior and failure handling

- Completed requests return the agent's reply as speech.
- Agent `failed` responses return a spoken error that includes the agent's error code and message.
- Connection failures, HTTP 401/403, 5xx responses, malformed payloads, and timeouts produce clear
  spoken errors without crashing or hanging the Assist pipeline.
- Conversation and confirmation requests use a 90-second bound, covering the agent's 30-second model
  timeout plus tool execution.
- Phase 1 grants the caller `read,write`; destructive tools are not advertised.
- Phase 2 handles `confirmation_required` by prompting for yes/no and calling `POST /confirm`.
  Approvals execute exactly once; declined, expired, and replayed confirmations execute nothing.

Confirmation tokens currently expire after 120 seconds. Voice users must answer promptly. If the
confirmation expires, the assistant asks the user to repeat the request; it does not retry
automatically.

### Troubleshooting

- If the integration is missing after rollout, confirm the pod restarted and
  `/config/custom_components/home_sweet_home_agent/manifest.json` exists in the container.
- If setup reports `cannot_connect`, confirm the pod can resolve and reach
  `agent.agent.svc.cluster.local:3400`.
- If requests report a credential error, rotate the token again and update the config entry with
  the new plaintext value. Removing and re-adding the entry replaces the stored token.
- If Assist still uses the wrong agent, re-select **Home Sweet Home Agent** in the pipeline.
