# ORBIT ESP32-C5 MicroPython prototype

from machine import Pin, SoftSPI
import network, time, framebuf, gc, os, math

try:
    import requests
except ImportError:
    import urequests as requests


# ======================================
# WIFI AND SERVER SETTINGS
# ======================================

SSID = 'RIT-STUDENT'
PASSWORD = 'RitStd@123'
API = 'http://192.168.223.183:8001'
TOKEN = 'orbit-local-demo-change-me'

W, H = 480, 320
MAP_TOP = 20
MAP_BOTTOM = H - 20
MAP_HEIGHT = MAP_BOTTOM - MAP_TOP
TOUCH_DEBUG = False

AUTO_SYNC_MS = 5000
MAP_TOUCH_MOVE_PX = 8
SAVED_POINT_RADIUS = 5
SELECTION_RADIUS = 7
BUTTON_FEEDBACK_MS = 180


# ======================================
# DISPLAY AND TOUCH PINS
# ======================================

cs = Pin(8, Pin.OUT, value=1)
dc = Pin(24, Pin.OUT)
rst = Pin(5, Pin.OUT)

tcs = Pin(4, Pin.OUT, value=1)
irq = Pin(1, Pin.IN, Pin.PULL_UP)

spi = SoftSPI(
    baudrate=10000000,
    polarity=0,
    phase=0,
    sck=Pin(10),
    mosi=Pin(23),
    miso=Pin(9)
)

wlan = network.WLAN(network.STA_IF)


# ======================================
# DISPLAY DRIVER
# ======================================

def cmd(c, data=None):

    tcs.value(1)
    cs.value(0)
    dc.value(0)

    spi.write(bytes((c,)))

    if data:
        dc.value(1)
        spi.write(data)

    cs.value(1)


def init_display():

    rst.value(0)
    time.sleep_ms(30)

    rst.value(1)
    time.sleep_ms(150)

    cmd(0x01)
    time.sleep_ms(150)

    cmd(0x11)
    time.sleep_ms(150)

    cmd(0x3A, b'\x66')
    cmd(0x36, b'\x28')

    cmd(0x29)
    time.sleep_ms(100)


# ======================================
# FRAMEBUFFER AND MAP CACHE
# ======================================

background = bytearray(W * MAP_HEIGHT * 2)
canvas = bytearray(W * H * 2)

fb = framebuf.FrameBuffer(
    canvas, W, H, framebuf.RGB565
)

map_pixels = memoryview(canvas)[W * MAP_TOP * 2:W * MAP_BOTTOM * 2]
map_fb = framebuf.FrameBuffer(map_pixels, W, MAP_HEIGHT, framebuf.RGB565)
row = bytearray(W * 3)

BLUE = 0x2D7F
TEAL = 0x2E39
TEAL_OUTLINE = 0xBFFF
HEADER_NAVY = 0x1169
RED = 0xF800
GRAY = 0xBDF7
WHITE = 0xFFFF
BLACK = 0


def flush(y0=0, y1=H-1, x0=0, x1=W-1):

    width = x1 - x0 + 1
    pixels = row if width == W else memoryview(row)[:width * 3]
    cmd(0x2A, bytes((x0 >> 8, x0 & 255, x1 >> 8, x1 & 255)))

    cmd(
        0x2B,
        bytes((
            y0 >> 8,
            y0 & 255,
            y1 >> 8,
            y1 & 255
        ))
    )

    cmd(0x2C)

    dc.value(1)
    cs.value(0)

    try:

        for y in range(y0, y1+1):

            j = (y * W + x0) * 2

            for x in range(width):

                v = canvas[j] | (canvas[j+1] << 8)
                j += 2

                k = x * 3

                r = (v >> 11) & 31
                g = (v >> 5) & 63
                b = v & 31

                row[k] = (r << 3) | (r >> 2)
                row[k+1] = (g << 2) | (g >> 4)
                row[k+2] = (b << 3) | (b >> 2)

            spi.write(pixels)

    finally:

        cs.value(1)


# ======================================
# TOUCHSCREEN
# ======================================

def touch_raw(command):

    cs.value(1)
    tcs.value(0)

    spi.init(
        baudrate=200000,
        polarity=0,
        phase=0
    )

    try:

        spi.write(bytes((command,)))

        b = spi.read(2, 0)

        return ((b[0] << 8) | b[1]) >> 3 & 4095

    finally:

        tcs.value(1)

        spi.init(
            baudrate=10000000,
            polarity=0,
            phase=0
        )


def touch():

    global last_touch_raw

    if irq.value():
        return None

    x = touch_raw(0xD0)
    y = touch_raw(0x90)

    if min(x, y) < 150:
        return None

    if TOUCH_DEBUG:
        last_touch_raw = (x, y)

    return (
        max(0, min(W - 1, 25 + (3774-y)*430//3519)),
        max(0, min(H - 1, 25 + (3750-x)*270//3115))
    )


# ======================================
# SURVEY STATE
# ======================================

session = None
survey_name = None
last_touch_raw = None
points = []
selected = None
selection_cursor = None
ready = False

map_revision = None
map_cached = False

last_auto_sync = time.ticks_ms()
pressed_button = None
button_pressed_at = 0


# ======================================
# STATUS BAR
# ======================================

def draw_header(name):
    global survey_name

    if name == survey_name:
        return

    survey_name = name
    title = name or 'No active survey'
    title = ''.join(c if 32 <= ord(c) <= 126 else '?' for c in title)
    limit = (W - 70) // 8
    if len(title) > limit:
        title = title[:limit - 3] + '...'

    fb.fill_rect(0, 0, W, MAP_TOP, HEADER_NAVY)
    fb.text('ORBIT', 8, 6, WHITE)
    fb.vline(57, 4, 12, TEAL)
    fb.text(title, 64, 6, WHITE)
    flush(0, MAP_TOP - 1)


def draw_button(name, refresh=False):
    if name == 'SYNC':
        x, width, text_x = 282, 73, 302
    else:
        x, width, text_x = 360, 119, 389

    pressed = name == pressed_button
    fb.fill_rect(x, 301, width, 18, TEAL if pressed else BLUE)
    if pressed:
        fb.rect(x, 301, width, 18, TEAL_OUTLINE)
    fb.text(name, text_x, 306, BLACK if pressed else WHITE)

    if refresh:
        flush(301, 318, x, x + width - 1)


def status(s, buttons=True):

    print(s)

    fb.fill_rect(0, 300, W if buttons else 282, 20, BLACK)
    fb.text(s[:34], 3, 306, WHITE)

    if buttons:
        draw_button('SYNC')
        draw_button('CAPTURE')
        flush(300, 319)
    else:
        flush(300, 319, 0, 281)


# ======================================
# WIFI CONNECTION
# ======================================

def connect():

    wlan.active(True)

    if not wlan.isconnected():

        wlan.connect(SSID, PASSWORD)

        for _ in range(60):

            if wlan.isconnected():
                break

            time.sleep_ms(500)

    if not wlan.isconnected():

        raise RuntimeError('Wi-Fi connection failed')

    print(wlan.ifconfig())


# ======================================
# API REQUESTS
# ======================================

def get_json(path, allow_empty=False):

    r = requests.get(
        API + path,
        headers={
            'X-Orbit-Device-Token': TOKEN
        }
    )

    try:

        if allow_empty and r.status_code == 204:
            return None

        if r.status_code != 200:

            raise RuntimeError(
                'HTTP ' + str(r.status_code)
            )

        return r.json()

    finally:

        r.close()


# ======================================
# FLOOR PLAN DOWNLOAD
# ======================================

def load_map():

    r = requests.get(
        API + '/api/device/survey/floorplan.compact.rgb565',
        headers={
            'X-Orbit-Device-Token': TOKEN
        }
    )

    try:

        if r.status_code != 200:

            raise RuntimeError(
                'Map HTTP ' + str(r.status_code)
            )

        view = memoryview(background)

        offset = 0

        while offset < len(view):

            chunk = r.raw.read(
                min(4096, len(view)-offset)
            )

            if not chunk:

                raise RuntimeError('Incomplete map')

            view[offset:offset+len(chunk)] = chunk

            offset += len(chunk)

    finally:

        r.close()


# ======================================
# POINTS AND DIRECTIONAL ARROWS
# ======================================

def pos(p):

    return (
        round(p['x'] * (W - 1)),
        round(p['y'] * (MAP_HEIGHT - 1))
    )


def dot(x, y, c, r=SAVED_POINT_RADIUS):

    for dy in range(-r, r+1):

        n = int(math.sqrt(r*r-dy*dy))

        map_fb.hline(
            x-n,
            y+dy,
            n*2+1,
            c
        )


def arrow(a, b):

    x, y = a
    u, v = b

    map_fb.line(x, y, u, v, BLUE)

    d = math.sqrt(
        (u-x)**2 + (v-y)**2
    )

    if d > 18:

        dx = (u-x)/d
        dy = (v-y)/d

        mx = (x+u)//2
        my = (y+v)//2

        for sign in (-1, 1):

            map_fb.line(
                mx,
                my,
                int(mx-9*dx+sign*5*dy),
                int(my-9*dy-sign*5*dx),
                BLUE
            )


def redraw(selection_regions=None):

    map_pixels[:] = background

    prev = None

    # Draw survey path.

    for p in points:

        if p.get('measurement_count', 0):

            q = pos(p)

            if prev:

                arrow(prev, q)

            prev = q

    # Draw saved survey points.

    for p in points:

        x, y = pos(p)

        dot(
            x,
            y,
            BLUE if p.get('measurement_count', 0)
            else GRAY
        )

        map_fb.text(
            p.get('label', ''),
            min(x+8, W - 32),
            max(0, min(y-4, MAP_HEIGHT - 10)),
            BLACK
        )

    if TOUCH_DEBUG:
        for x, y in ((60, 40), (W // 2, MAP_HEIGHT // 2), (W - 61, MAP_HEIGHT - 41)):
            map_fb.hline(x - 5, y, 11, TEAL)
            map_fb.vline(x, y - 5, 11, TEAL)

    # Draw currently selected position.

    if selection_cursor is not None:
        dot(*selection_cursor, RED, SELECTION_RADIUS)

    if selection_regions is None:
        flush(MAP_TOP, MAP_BOTTOM - 1)
    else:
        for x0, y0, x1, y1 in selection_regions:
            flush(y0 + MAP_TOP, y1 + MAP_TOP, x0, x1)


# ======================================
# MANUAL SYNCHRONIZATION
# WITH FLOOR PLAN CACHING
# ======================================

def sync(refresh_map=True):

    global session, points, selected, selection_cursor, ready
    global map_revision, map_cached
    global last_auto_sync

    ready = False
    selected = None
    selection_cursor = None

    status('Synchronizing...')

    connect()

    meta = get_json('/api/device/survey')

    if not meta.get('active'):
        draw_header('')
        map_fb.fill(BLACK)
        flush(MAP_TOP, MAP_BOTTOM - 1)
        raise RuntimeError('No active survey')

    new_session = meta['session_id']
    new_revision = meta.get('floorplan_revision')

    if (
        refresh_map
        or not map_cached
        or session != new_session
        or map_revision != new_revision
    ):

        print('Downloading floor plan...')

        map_cached = False

        load_map()

        map_cached = True
        map_revision = new_revision

        print('Floor plan cached in RAM')

    else:

        print('Using cached floor plan')

    session = new_session

    print('Fetching survey points...')

    points = get_json('/api/device/survey/points')

    if isinstance(points, dict):

        points = points['points']

    print('Points received:', len(points))

    draw_header(meta.get('name') or '')
    redraw()

    ready = True

    last_auto_sync = time.ticks_ms()

    status('Tap anywhere')


# ======================================
# AUTOMATIC POINT SYNCHRONIZATION
# ======================================

def auto_sync():

    global points, selected, selection_cursor, last_auto_sync
    global ready, session, map_cached

    now = time.ticks_ms()

    if time.ticks_diff(
        now, last_auto_sync
    ) < AUTO_SYNC_MS:

        return

    last_auto_sync = now

    if not wlan.isconnected():

        return

    try:

        meta = get_json('/api/device/survey')

        # Handle deactivated survey.

        if not meta.get('active'):

            draw_header('')
            if ready:

                ready = False
                selected = None
                selection_cursor = None
                points = []
                session = None
                map_cached = False

                map_fb.fill(BLACK)
                flush(MAP_TOP, MAP_BOTTOM - 1)

                status('No active survey')

            return

        # Handle a newly activated survey
        # or changed floor plan.

        if (
            not ready
            or meta['session_id'] != session
            or meta.get('floorplan_revision') != map_revision
        ):

            sync()
            return

        draw_header(meta.get('name') or '')

        latest = get_json(
            '/api/device/survey/points'
        )

        if isinstance(latest, dict):

            latest = latest['points']

        # Do nothing if points are unchanged.

        if latest == points:

            return

        print('Automatic sync: points changed')

        points = latest

        # Update or remove a selected saved point
        # if it has changed on the laptop.

        if selected is not None:

            pid = (
                selected.get('id')
                or selected.get('point_id')
            )

            if pid:

                updated_selection = None

                for p in points:

                    current_id = (
                        p.get('id')
                        or p.get('point_id')
                    )

                    if current_id == pid:

                        updated_selection = p
                        break

                selected = updated_selection
                if selected is None:
                    selection_cursor = None

        # Redraw from cached background.
        # Deleted points and old arrows disappear.

        redraw()

        if selected:

            status(
                'Selected ' +
                selected.get('label', 'NEW')
            )

        else:

            status('Points updated')

    except Exception as e:

        print('Auto-sync error:', e)


# ======================================
# SELECT OR CREATE A POINT
# ======================================

def choose(x, y):

    global selected, selection_cursor

    y -= MAP_TOP
    cursor = (x, y)
    next_selection = None
    nearest_distance = SAVED_POINT_RADIUS**2 + 1
    for p in points:
        u, v = pos(p)
        distance = (x - u)**2 + (y - v)**2
        if distance < nearest_distance:
            next_selection = p
            nearest_distance = distance

    if next_selection is None:
        next_selection = {
            'x': x / (W - 1),
            'y': y / (MAP_HEIGHT - 1),
            'label': 'NEW'
        }

    if TOUCH_DEBUG:
        print('TOUCH raw', last_touch_raw, 'screen', (x, y + MAP_TOP),
              'marker', (x, y + MAP_TOP), 'point', next_selection['label'])

    if next_selection == selected and cursor == selection_cursor:
        return

    # The saved point decides where to attach a reading. The red cursor
    # follows the touchscreen pixel, even inside a saved point marker.
    regions = [selection_bounds(cursor)]
    if selection_cursor is not None:
        regions.append(selection_bounds(selection_cursor))

    selected = next_selection
    selection_cursor = cursor
    redraw(regions)

    status('Selected ' + selected['label'], buttons=False)


def selection_bounds(cursor):
    x, y = cursor
    radius = SELECTION_RADIUS
    return (
        max(0, x - radius), max(0, y - radius),
        min(W - 1, x + radius), min(MAP_HEIGHT - 1, y + radius)
    )


# ======================================
# REAL CSI NOISE FLOOR COLLECTION
# ======================================

def collect_noise():

    noise_results = {}

    enabled = False

    try:

        if not wlan.isconnected():

            connect()

        status('Measuring noise floor...')

        wlan.csi_enable(buffer_size=32)

        enabled = True

        # Generate incoming Wi-Fi traffic.

        try:

            get_json('/api/device/survey')

            get_json('/api/device/survey/points')

        except Exception as e:

            print('CSI traffic error:', e)

        start = time.ticks_ms()

        while time.ticks_diff(
            time.ticks_ms(), start
        ) < 1200:

            packet = wlan.csi_read()

            if packet is None:

                time.sleep_ms(20)
                continue

            if len(packet) < 17:

                continue

            channel = packet[1]
            noise = packet[16]

            if not isinstance(channel, int):

                continue

            if not isinstance(noise, (int, float)):

                continue

            # Reject invalid noise values.

            if not -120 <= noise <= -20:

                continue

            if not (
                1 <= channel <= 14
                or 32 <= channel <= 177
            ):

                continue

            if channel not in noise_results:

                noise_results[channel] = [0, 0]

            noise_results[channel][0] += noise
            noise_results[channel][1] += 1

    except Exception as e:

        print('CSI collection error:', e)

    finally:

        if enabled:

            try:

                if hasattr(wlan, 'csi_disable'):

                    wlan.csi_disable()

                else:

                    wlan.csi_enable(0)

            except Exception as e:

                print('CSI disable error:', e)

    averages = {}

    for channel, values in noise_results.items():

        total, count = values

        if count > 0:

            averages[channel] = total / count

            print(
                'Channel:', channel,
                'Noise:', averages[channel],
                'dBm',
                'Samples:', count
            )

    if not averages:

        print('No valid CSI noise samples received')

    return averages


# ======================================
# THREE-PASS WIFI SCANNING
# WITH NOISE FLOOR AND SNR
# ======================================

def scan():

    results = {}

    for i in range(3):

        status('Scanning %d/3' % (i+1))

        for ssid, bssid, ch, rssi, auth, hidden in wlan.scan():

            if (
                not (1 <= ch <= 14 or 32 <= ch <= 177)
                or not -120 <= rssi <= 0
            ):

                continue

            key = ':'.join(
                '%02x' % b for b in bssid
            )

            if key not in results:

                results[key] = [
                    ssid.decode('utf-8', 'ignore'),
                    ch,
                    0,
                    0
                ]

            results[key][2] += rssi
            results[key][3] += 1

        time.sleep_ms(250)

    # Collect radio-reported noise floor.

    noise_by_channel = collect_noise()

    key = ''.join(
        '%02x' % b for b in os.urandom(8)
    )

    readings = []

    for bssid, (ssid, ch, total, n) in results.items():

        freq = (
            2484 if ch == 14
            else (
                2407 + 5*ch if ch < 14
                else 5000 + 5*ch
            )
        )

        avg_rssi = total / n

        reading = {

            'measurement_id':
                'c5-' + key + '-' + str(len(readings)),

            'ssid': ssid[:32],

            'bssid': bssid,

            'channel': ch,

            'band':
                '2.4GHz' if ch <= 14 else '5GHz',

            'frequency_mhz': freq,

            'rssi_dbm': avg_rssi,

            'rssi_sample_count': n,

            'noise_validated': False

        }

        # Match measured noise to the correct channel.

        if ch in noise_by_channel:

            noise = round(
                noise_by_channel[ch], 1
            )

            snr = round(
                avg_rssi - noise, 1
            )

            reading['noise_dbm'] = noise

            reading['snr_db'] = snr

            print(
                ssid,
                bssid,
                'RSSI:', round(avg_rssi, 1),
                'Noise:', noise,
                'SNR:', snr
            )

        readings.append(reading)

    print(
        'Channels:',
        [r['channel'] for r in readings]
    )

    print(
        'Readings with noise and SNR:',
        sum(
            1 for r in readings
            if 'snr_db' in r
        ),
        '/',
        len(readings)
    )

    return readings


# ======================================
# CAPTURE AND UPLOAD
# ======================================

def capture():

    if not ready:
        status('Sync a survey first')
        return

    connect()
    pending = get_json('/api/device/pending-capture', allow_empty=True)
    pid = (selected.get('id') or selected.get('point_id')) if selected else None

    # Keep the capture ID from before the scan. The backend checks whether
    # that exact request is still valid when the readings arrive.
    if (
        pending
        and pending['session_id'] == session
        and (selected is None or pending['point_id'] == pid)
    ):
        assignment = {'capture_id': pending['id']}
    elif pid:
        assignment = {'point_id': pid}
    elif selected is not None:
        assignment = {'x': selected['x'], 'y': selected['y']}
    else:
        status('Tap a location first')
        return

    readings = scan()

    if not readings:

        raise RuntimeError('No APs detected')

    connect()

    status('Uploading...')

    payload = {

        'schema_version': 1,

        'session_id': session,

        'source': 'device',

        'assignment': assignment,

        'device': {

            'device_id': 'orbit-esp32-c5-01',

            'firmware': 'micropython-test',

            'uptime_ms': time.ticks_ms()

        },

        'readings': readings

    }

    r = requests.post(
        API + '/api/measurements',
        json=payload
    )

    try:

        if r.status_code == 409 and 'capture_id' in assignment:
            try:
                detail = r.json().get('detail')
            except ValueError:
                detail = None
            if isinstance(detail, dict):
                code = detail.get('code')
                if code == 'capture_cancelled':
                    raise RuntimeError('Capture cancelled - rearm')
                if code == 'capture_expired':
                    raise RuntimeError('Capture expired - rearm')
            raise RuntimeError('Capture rejected - rearm')

        print(
            'Upload',
            r.status_code,
            r.text
        )

        if r.status_code not in (200, 201):

            raise RuntimeError(
                'Upload HTTP ' + str(r.status_code)
            )

    finally:

        r.close()

    status('Saved to laptop')

    # Reuse cached floor plan.

    try:

        sync(False)

        status('Saved - tap next point')

    except Exception as e:

        print('Saved, but sync failed:', e)

        status('Saved - press SYNC')


# ======================================
# STARTUP
# ======================================

init_display()

fb.fill(BLACK)
draw_header('')

status('ORBIT starting')

try:

    sync()

except Exception as e:

    print(e)

    status(str(e))


# ======================================
# MAIN TOUCHSCREEN LOOP
# WITH AUTOMATIC SYNCHRONIZATION
# ======================================

held = False
map_touch = None


def handle_touch(t):

    global held, map_touch, pressed_button, button_pressed_at, last_auto_sync

    if t is None:
        held = False
        map_touch = None
        if (
            pressed_button is not None
            and time.ticks_diff(time.ticks_ms(), button_pressed_at) >= BUTTON_FEEDBACK_MS
        ):
            previous_button = pressed_button
            pressed_button = None
            draw_button(previous_button, refresh=True)
        return

    x, y = t

    if held:
        # A quick retap can arrive between reads without an observed release.
        # Ignore small coordinate changes from a stationary press.
        if MAP_TOP <= y < MAP_BOTTOM and map_touch is not None:
            u, v = map_touch
            if (x - u)**2 + (y - v)**2 >= MAP_TOUCH_MOVE_PX**2:
                map_touch = t
                choose(x, y)
        return

    held = True

    if y < MAP_BOTTOM:
        if ready and y >= MAP_TOP:
            map_touch = t
            choose(x, y)
        return

    if x < 282:
        return

    previous_button = pressed_button
    pressed_button = 'CAPTURE' if x >= 360 else 'SYNC'
    if previous_button is not None and previous_button != pressed_button:
        draw_button(previous_button, refresh=True)
    draw_button(pressed_button, refresh=True)
    button_pressed_at = time.ticks_ms()

    if pressed_button == 'CAPTURE':
        capture()
    else:
        sync()

    last_auto_sync = time.ticks_ms()


while True:

    try:

        t = touch()
        handle_touch(t)

        if t is None:
            auto_sync()

    except Exception as e:

        print(e)

        status(str(e))

    time.sleep_ms(60)
