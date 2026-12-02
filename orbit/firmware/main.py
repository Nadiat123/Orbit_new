# ORBIT ESP32-C5 MicroPython prototype

from machine import Pin, SoftSPI
import network, time, framebuf, gc, os, math, json, socket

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
LINK_TEST_BYTES = 128 * 1024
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


TOUCH_CAL_FILE = '/orbit_touch_v1.json'
TOUCH_TARGETS = ((45, 35), (W - 46, 35), (45, H - 36), (W - 46, H - 36),
                 (W // 2, H // 2))
FORCE_TOUCH_CALIBRATION = False
touch_calibration = None


def sample_touch(count=4, interval_ms=0):
    if irq.value():
        return None

    # The first conversion can be unstable as the panel settles.
    touch_raw(0xD0)
    touch_raw(0x90)

    total_x = total_y = valid = 0
    for _ in range(count - 1):
        if interval_ms:
            time.sleep_ms(interval_ms)
        x = touch_raw(0xD0)
        y = touch_raw(0x90)
        if x >= 150 and y >= 150:
            total_x += x
            total_y += y
            valid += 1

    if irq.value() or valid <= (count - 1) // 2:
        return None

    return (total_x + valid // 2) // valid, (total_y + valid // 2) // valid


def fit_touch_calibration(samples):
    if len(samples) != len(TOUCH_TARGETS):
        raise ValueError('Incomplete touch calibration')
    if any(len(p) != 2 or any(type(v) is not int or v < 150 or v > 4095 for v in p) for p in samples):
        raise ValueError('Invalid touch samples')

    tl, tr, bl, br, _ = samples
    raw_center = tuple((tl[i] + tr[i] + bl[i] + br[i]) / 4 for i in range(2))
    # Average opposite edges to fit both axes and correct for skew.
    ux, uy = tuple((tr[i] + br[i] - tl[i] - bl[i]) / 2 for i in range(2))
    vx, vy = tuple((bl[i] + br[i] - tl[i] - tr[i]) / 2 for i in range(2))
    determinant = ux * vy - uy * vx
    if abs(determinant) < 1000000:
        raise ValueError('Touch targets were too close')

    left, top = TOUCH_TARGETS[0]
    right, bottom = TOUCH_TARGETS[3]
    scale_x = (right - left) / determinant
    scale_y = (bottom - top) / determinant
    calibration = (raw_center[0], raw_center[1], (left + right) / 2,
                   (top + bottom) / 2, vy * scale_x, -vx * scale_x,
                   -uy * scale_y, ux * scale_y)

    for raw, target in zip(samples, TOUCH_TARGETS):
        x, y = calibrated_touch(raw, calibration)
        if abs(x - target[0]) > 7 or abs(y - target[1]) > 7:
            raise ValueError('Touch target missed')
    return calibration


def calibrated_touch(raw, calibration):
    raw_x, raw_y, center_x, center_y, xx, xy, yx, yy = calibration
    dx, dy = raw[0] - raw_x, raw[1] - raw_y
    x = int(center_x + xx * dx + xy * dy + 0.5)
    y = int(center_y + yx * dx + yy * dy + 0.5)
    return max(0, min(W - 1, x)), max(0, min(H - 1, y))


def touch():
    global last_touch_raw

    raw = sample_touch()
    if raw is None:
        return None

    if TOUCH_DEBUG:
        last_touch_raw = raw

    return calibrated_touch(raw, touch_calibration)


def show_touch_calibration(index, previous):
    x, y = TOUCH_TARGETS[index]
    if previous is None:
        fb.fill(HEADER_NAVY)
        fb.text('ORBIT  TOUCH CALIBRATION', 8, 7, WHITE)
        fb.text('Touch and briefly hold the center of each +.', 8, H - 15, WHITE)
    else:
        px, py = previous
        fb.fill_rect(px - 10, py - 10, 21, 21, HEADER_NAVY)

    fb.fill_rect(W - 48, 5, 48, 12, HEADER_NAVY)
    fb.text('%d/5' % (index + 1), W - 40, 7, WHITE)
    fb.hline(x - 9, y, 19, TEAL_OUTLINE)
    fb.vline(x, y - 9, 19, TEAL_OUTLINE)

    if previous is None:
        flush()
    else:
        flush(5, 16, W - 48, W - 1)
        flush(py - 10, py + 10, px - 10, px + 10)
        flush(y - 9, y + 9, x - 9, x + 9)


def initialize_touch_calibration():
    if not FORCE_TOUCH_CALIBRATION:
        try:
            with open(TOUCH_CAL_FILE, 'r') as file:
                calibration = fit_touch_calibration(json.load(file))
            print('Loaded touchscreen calibration')
            return calibration
        except (OSError, ValueError, TypeError):
            pass

    while True:
        samples = []
        previous = None
        for i, target in enumerate(TOUCH_TARGETS):
            show_touch_calibration(i, previous)
            while not irq.value():
                time.sleep_ms(20)
            while True:
                while irq.value():
                    time.sleep_ms(20)
                time.sleep_ms(35)
                sample = sample_touch(7, 4)
                if sample is not None:
                    samples.append(sample)
                    break
                while not irq.value():
                    time.sleep_ms(20)
            previous = target

        while not irq.value():
            time.sleep_ms(20)

        try:
            calibration = fit_touch_calibration(samples)
            break
        except ValueError as error:
            print('Touch calibration retry:', error)
            fb.fill_rect(0, H - 19, W, 19, HEADER_NAVY)
            fb.text('Missed target. Tap the center of each + again.', 8, H - 15, WHITE)
            flush(H - 19, H - 1)
            time.sleep_ms(1200)

    try:
        with open(TOUCH_CAL_FILE, 'w') as file:
            json.dump(samples, file)
        print('Saved touchscreen calibration')
    except OSError as error:
        print('Touch calibration active for this run:', error)

    return calibration

# ======================================
# SURVEY STATE
# ======================================

session = None
survey_name = None
survey_mode = None
survey_ssid = None
last_touch_raw = None
points = []
selected = None
selection_cursor = None
ready = False

map_revision = None
map_cached = False
activation_baseline = None
sync_notice = None
last_wifi_attempt = None
pending_upload = None
pending_upload_cursor = None
http_timeout_supported = True
status_message = None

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

    global status_message
    status_message = s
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

def wifi_ready():
    global last_wifi_attempt

    if wlan.isconnected():
        last_wifi_attempt = None
        return True

    now = time.ticks_ms()
    if last_wifi_attempt is None or time.ticks_diff(now, last_wifi_attempt) >= 10000:
        last_wifi_attempt = now
        wlan.active(True)
        try:
            wlan.connect(SSID, PASSWORD)
        except OSError as error:
            print('Wi-Fi reconnect:', error)

    return wlan.isconnected()


def connect():
    if not wifi_ready():
        raise RuntimeError('Wi-Fi offline - retrying')

# ======================================
# API REQUESTS
# ======================================

def request(send, path, **options):
    global http_timeout_supported

    if http_timeout_supported:
        try:
            return send(API + path, timeout=6, **options)
        except TypeError as error:
            if 'keyword' not in str(error) and 'timeout' not in str(error):
                raise
            http_timeout_supported = False

    return send(API + path, **options)


def get_json(path, allow_empty=False):

    r = request(
        requests.get, path,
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

def load_map(scope, view):
    gc.collect()

    # Keep the map stream on the ESP32's original socket read path.
    r = requests.get(
        API + '/api/device/survey/floorplan.compact.rgb565' + scope,
        headers={
            'X-Orbit-Device-Token': TOKEN
        }
    )

    try:

        if r.status_code != 200:

            raise RuntimeError(
                'Map HTTP ' + str(r.status_code)
            )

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
        for x, y in TOUCH_TARGETS:
            fb.hline(x - 5, y, 11, TEAL)
            fb.vline(x, y - 5, 11, TEAL)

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

def point_overlays(items):
    markers = set()
    path = []
    for item in items:
        x, y = pos(item)
        measured = bool(item.get('measurement_count', 0))
        markers.add((x, y, item.get('label', ''), measured))
        if measured:
            path.append((x, y))
    return markers, set(zip(path, path[1:]))


def changed_overlay_regions(previous, current):
    old_markers, old_arrows = point_overlays(previous)
    new_markers, new_arrows = point_overlays(current)
    regions = []
    for x, y, label, _ in old_markers ^ new_markers:
        label_x = min(x + 8, W - 32)
        label_y = max(0, min(y - 4, MAP_HEIGHT - 10))
        regions.append((max(0, min(x - SAVED_POINT_RADIUS, label_x)), max(0, min(y - SAVED_POINT_RADIUS, label_y)),
                        min(W - 1, max(x + SAVED_POINT_RADIUS, label_x + 8 * len(label) - 1)),
                        min(MAP_HEIGHT - 1, max(y + SAVED_POINT_RADIUS, label_y + 7))))
    for (x, y), (u, v) in old_arrows ^ new_arrows:
        regions.append((max(0, min(x, u) - 11), max(0, min(y, v) - 11),
                        min(W - 1, max(x, u) + 11), min(MAP_HEIGHT - 1, max(y, v) + 11)))
    return regions


def restore_display():
    try:
        init_display()
        if ready:
            redraw([])
        flush()
        print('Display repainted')
    except Exception as error:
        print('Display recovery failed:', error)


def sync():
    global session, points, selected, selection_cursor, ready
    global map_revision, map_cached, activation_baseline, survey_mode, survey_ssid

    meta = get_json('/api/device/survey')
    if 'activation_id' not in meta:
        raise RuntimeError('Restart laptop backend')
    activation = meta['activation_id'] or ''

    # Ignore the previous boot's selection. A new click generates a new ID
    # even if the laptop sends the same survey again.
    if activation_baseline is None:
        activation_baseline = activation
        return

    if not meta.get('active'):
        activation_baseline = activation
        if ready:
            ready = False
            selected = None
            selection_cursor = None
            points = []
            session = None
            survey_mode = None
            survey_ssid = None
            map_cached = False
            draw_header('')
            map_fb.fill(BLACK)
            flush(MAP_TOP, MAP_BOTTOM - 1)
        return

    if not ready and activation == activation_baseline:
        return

    new_session = meta['session_id']
    new_revision = meta.get('floorplan_revision')
    scope = '?session_id=' + new_session
    needs_map = not map_cached or session != new_session or map_revision != new_revision
    latest = get_json('/api/device/survey/points' + scope)
    if isinstance(latest, dict):
        latest = latest['points']

    if needs_map:
        status('Downloading floor plan...')
        # Only use the display canvas as scratch space when there is an old
        # map to protect. The first map can stream straight into the cache.
        target = map_pixels if map_cached else memoryview(background)
        load_map(scope, target)
        print('Floor plan received:', len(target), 'bytes')
        current = get_json('/api/device/survey')
        if (
            not current.get('active')
            or current.get('session_id') != new_session
            or current.get('floorplan_revision') != new_revision
        ):
            raise RuntimeError('Survey changed - retrying')

        if map_cached:
            memoryview(background)[:] = target
        status('Drawing floor plan...')
        map_cached = True
        map_revision = new_revision
        session = new_session
        survey_mode = current.get('survey_mode')
        survey_ssid = current.get('survey_ssid')
        selected = None
        selection_cursor = None
        points = latest
        ready = True
        draw_header(current.get('name') or '')
        redraw()
        print('Floor plan displayed')
        status('Tap anywhere')
        return True

    draw_header(meta.get('name') or '')
    if latest == points:
        return

    regions = changed_overlay_regions(points, latest)
    points = latest
    if selected is not None:
        pid = selected.get('id') or selected.get('point_id')
        if pid:
            selected = next((p for p in points if (p.get('id') or p.get('point_id')) == pid), None)
            if selected is None:
                if selection_cursor is not None:
                    regions.append(selection_bounds(selection_cursor))
                selection_cursor = None

    if regions:
        redraw(regions)
    status('Selected ' + selected.get('label', 'NEW') if selected else 'Points updated')
    return True


def report_sync(message):
    global sync_notice
    sync_notice = message
    if status_message != message:
        status(message)


def auto_sync(force=False):
    global last_auto_sync, sync_notice

    now = time.ticks_ms()
    if not force and time.ticks_diff(now, last_auto_sync) < AUTO_SYNC_MS:
        return
    last_auto_sync = now

    uploaded = False
    try:
        if not wifi_ready():
            report_sync('Capture queued - Wi-Fi offline' if pending_upload else 'Connecting Wi-Fi...')
            return

        if pending_upload:
            upload_pending()
            uploaded = True

        refreshed = sync()
        if not ready:
            report_sync('Send survey from laptop')
        elif sync_notice is not None:
            sync_notice = None
            if not refreshed and not uploaded:
                status('Selected ' + selected.get('label', 'NEW') if selected else 'Tap anywhere')
        if uploaded:
            status('Saved - tap next point')
    except OSError as error:
        print('Network sync:', error)
        if uploaded:
            report_sync('Saved - sync retrying')
        else:
            report_sync('Capture queued - retrying' if pending_upload else 'Laptop offline - retrying')
    except Exception as error:
        print('Sync error:', error)
        report_sync('Saved - sync retrying' if uploaded else str(error))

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

def require_active_network(target):
    if not wlan.isconnected():
        raise RuntimeError('Active Wi-Fi is offline')
    connected = wlan.config('ssid')
    if isinstance(connected, bytes):
        connected = connected.decode('utf-8', 'ignore')
    if connected != target:
        raise RuntimeError('ESP32 needs selected Wi-Fi')


def link_host_port():
    authority = API.split('/', 3)[2]
    host, separator, port = authority.partition(':')
    return host, int(port) if separator else 80


def probe_udp(host, port):
    address = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_DGRAM)[0][-1]
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    samples = []
    sent = 0
    try:
        sock.connect(address)
        for _ in range(8):
            packet = b'ORBIT' + os.urandom(7)
            started = time.ticks_us()
            sock.settimeout(0.3)
            if sock.send(packet) != len(packet):
                continue
            sent += 1
            try:
                while True:
                    reply = sock.recv(32)
                    elapsed = time.ticks_diff(time.ticks_us(), started)
                    if reply == packet:
                        if elapsed <= 300000:
                            samples.append(elapsed / 1000)
                        break
                    remaining = 300000 - elapsed
                    if remaining <= 0:
                        break
                    sock.settimeout(remaining / 1000000)
            except OSError:
                pass
            time.sleep_ms(15)
    finally:
        sock.close()

    if not samples:
        return {}
    result = {
        'link_rtt_ms': round(sum(samples) / len(samples), 2),
        'packet_loss_pct': round((sent - len(samples)) * 100 / sent, 1)
    }
    if len(samples) > 1:
        variation = sum(abs(right - left) for left, right in zip(samples, samples[1:]))
        result['link_jitter_ms'] = round(variation / (len(samples) - 1), 2)
    return result


def measure_http_rtt():
    total = count = 0
    for _ in range(3):
        started = time.ticks_us()
        try:
            get_json('/api/health')
        except (OSError, RuntimeError, ValueError):
            continue
        total += time.ticks_diff(time.ticks_us(), started)
        count += 1
    if not count:
        raise RuntimeError('Laptop API probe failed')
    return round(total / (1000 * count), 2)


def measure_download():
    started = time.ticks_us()
    response = request(requests.get, '/api/device/link/download',
                       headers={'X-Orbit-Device-Token': TOKEN})
    try:
        if response.status_code != 200:
            raise RuntimeError('Download test HTTP ' + str(response.status_code))
        received = 0
        while received < LINK_TEST_BYTES:
            block = response.raw.read(min(4096, LINK_TEST_BYTES - received))
            if not block:
                raise RuntimeError('Incomplete download test')
            received += len(block)
        return round(received * 8 / max(1, time.ticks_diff(time.ticks_us(), started)), 3)
    finally:
        response.close()


def measure_upload(host, port):
    block = bytes(4096)
    header = ('POST /api/device/link/upload HTTP/1.1\r\nHost: %s:%d\r\n'
              'X-Orbit-Device-Token: %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n'
              % (host, port, TOKEN, LINK_TEST_BYTES)).encode()
    address = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][-1]
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(4)
        started = time.ticks_us()
        sock.connect(address)
        sock.write(header)
        for _ in range(LINK_TEST_BYTES // len(block)):
            if sock.write(block) != len(block):
                raise RuntimeError('Incomplete upload test')
        response = sock.readline().split()
        if len(response) < 2 or response[1] != b'204':
            raise RuntimeError('Laptop did not accept upload test')
        return round(LINK_TEST_BYTES * 8 / max(1, time.ticks_diff(time.ticks_us(), started)), 3)
    finally:
        sock.close()


def measure_active_link(target):
    require_active_network(target)
    host, port = link_host_port()
    metrics = {}
    status('Measuring link latency...')
    try:
        udp_port = get_json('/api/device/link/config').get('udp_port')
        if udp_port:
            metrics = probe_udp(host, udp_port)
    except (OSError, RuntimeError, ValueError, AttributeError) as error:
        print('UDP link test:', error)

    if 'link_rtt_ms' not in metrics:
        metrics['link_rtt_ms'] = measure_http_rtt()

    status('Measuring download...')
    try:
        metrics['download_mbps'] = measure_download()
    except (OSError, RuntimeError, ValueError, AttributeError) as error:
        print('Download test:', error)

    status('Measuring upload...')
    try:
        metrics['upload_mbps'] = measure_upload(host, port)
    except (OSError, RuntimeError, ValueError, AttributeError) as error:
        print('Upload test:', error)

    require_active_network(target)
    print('Active link metrics:', metrics)
    return metrics

def scan(mode=None, target=None):
    if mode == 'active':
        require_active_network(target)

    results = {}

    for i in range(3):

        status('Scanning %d/3' % (i+1))

        for ssid, bssid, ch, rssi, auth, hidden in wlan.scan():

            if (
                not (1 <= ch <= 14 or 32 <= ch <= 177)
                or not -120 <= rssi <= 0
            ):

                continue

            name = ssid.decode('utf-8', 'ignore')
            if mode == 'active' and name != target:
                continue

            key = ':'.join(
                '%02x' % b for b in bssid
            )

            if key not in results:

                results[key] = [
                    name,
                    ch,
                    0,
                    0
                ]

            results[key][2] += rssi
            results[key][3] += 1

        time.sleep_ms(250)

    # Collect radio-reported noise floor.

    if not results:
        return []
    noise_by_channel = {} if mode == 'passive' else collect_noise()
    link_metrics = measure_active_link(target) if mode == 'active' else {}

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

        reading.update(link_metrics)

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
    if pending_upload:
        auto_sync(force=True)
        return

    if not ready:
        status('Send survey from laptop')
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

    capture_readings(assignment)


def capture_readings(assignment):
    global pending_upload, pending_upload_cursor

    readings = scan(survey_mode, survey_ssid)

    if not readings:

        raise RuntimeError('Selected Wi-Fi not detected' if survey_mode == 'active' else 'No APs detected')

    pending_upload_cursor = selection_cursor
    pending_upload = {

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

    auto_sync(force=True)


def upload_pending():
    global pending_upload, pending_upload_cursor, selected, selection_cursor

    payload = pending_upload
    cursor = pending_upload_cursor
    status('Uploading...')
    r = request(requests.post, '/api/measurements', json=payload)
    try:
        if r.status_code == 429 or r.status_code >= 500:
            raise RuntimeError('Capture queued - retrying')

        pending_upload = None
        pending_upload_cursor = None
        if r.status_code == 409 and 'capture_id' in payload['assignment']:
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

        print('Upload', r.status_code)
        if r.status_code not in (200, 201):
            raise RuntimeError('Upload HTTP ' + str(r.status_code))
    finally:
        r.close()

    if payload['session_id'] == session and cursor is not None and cursor == selection_cursor:
        region = selection_bounds(cursor)
        selected = None
        selection_cursor = None
        redraw([region])


# ======================================
# STARTUP
# ======================================

init_display()
touch_calibration = initialize_touch_calibration()

fb.fill(BLACK)
draw_header('')

flush(MAP_TOP, MAP_BOTTOM - 1)
status('ORBIT starting')
auto_sync(force=True)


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
        auto_sync(force=True)
        restore_display()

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
