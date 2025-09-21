# chrome_helper.py
import socket
import shutil
import subprocess
import time
import os

def is_port_open(host='127.0.0.1', port=9222, timeout=0.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        s.close()
        return True
    except Exception:
        return False

def find_chrome_binary():
    # Ordered candidates (common names)
    candidates = ['google-chrome', 'google-chrome-stable', 'chrome', 'chromium', 'chromium-browser']
    for name in candidates:
        path = shutil.which(name)
        if path:
            return path
    return None

def get_pid_using_port(port=9222):
    """
    Try to detect PID using the port. Returns PID (int) or None.
    Uses lsof/ss/netsat depending on availability.
    """
    # Try lsof first
    lsof = shutil.which("lsof")
    if lsof:
        try:
            out = subprocess.check_output([lsof, "-i", f":{port}", "-t"], stderr=subprocess.DEVNULL).decode().strip()
            if out:
                return int(out.splitlines()[0])
        except subprocess.CalledProcessError:
            pass

    # Try ss
    ss = shutil.which("ss")
    if ss:
        try:
            out = subprocess.check_output([ss, "-ltnp"], stderr=subprocess.DEVNULL).decode()
            for line in out.splitlines():
                if f":{port} " in line or f":{port}\t" in line:
                    # look for pid=NNN
                    import re
                    m = re.search(r"pid=(\d+)", line)
                    if m:
                        return int(m.group(1))
        except Exception:
            pass

    # Try netstat
    netstat = shutil.which("netstat")
    if netstat:
        try:
            out = subprocess.check_output([netstat, "-ltnp"], stderr=subprocess.DEVNULL).decode()
            for line in out.splitlines():
                if f":{port} " in line or f":{port}\t" in line:
                    import re
                    m = re.search(r"(\d+)/", line)
                    if m:
                        # sometimes shows "1234/chrome"
                        try:
                            return int(m.group(1))
                        except:
                            pass
        except Exception:
            pass

    return None

def kill_pid(pid):
    try:
        os.kill(pid, 15)
        time.sleep(0.5)
        # if still alive, force kill
        try:
            os.kill(pid, 0)
            os.kill(pid, 9)
        except OSError:
            pass
        return True
    except Exception:
        return False

def start_chrome_debug(chrome_path=None, port=9222, user_data_dir=None, headless=False, extra_flags=None):
    if not chrome_path:
        chrome_path = find_chrome_binary()
    if not chrome_path:
        raise FileNotFoundError("Chrome/Chromium not found in PATH. Please install Google Chrome or Chromium.")
    if not user_data_dir:
        user_data_dir = os.path.expanduser('~/.config/cursor-chrome-profile')
    os.makedirs(user_data_dir, exist_ok=True)

    cmd = [
        chrome_path,
        f'--remote-debugging-port={port}',
        '--remote-debugging-address=127.0.0.1',
        f'--user-data-dir={user_data_dir}',
        '--no-first-run',
        '--no-default-browser-check'
    ]
    if headless:
        cmd += ['--headless=new', '--no-sandbox', '--disable-dev-shm-usage']
    if extra_flags:
        cmd += extra_flags

    # Start detached process (non-blocking)
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        raise

    # wait until port open or timeout
    for i in range(20):
        if is_port_open(port=port):
            return True
        time.sleep(0.5)
    return False

def ensure_chrome_running(port=9222, prefer_headful=True, user_data_dir=None):
    """
    Ensures DevTools endpoint is available.
    - If something already listens on port -> returns True.
    - Else tries to start chrome. If still not available -> returns False.
    """
    if is_port_open(port=port):
        return True

    pid = get_pid_using_port(port=port)
    if pid:
        # If a PID exists but port not responding to socket connect, try to kill it
        try:
            # Only kill if the process is chrome/chromium (best-effort)
            # Read /proc/<pid>/cmdline to verify name (Linux)
            try:
                with open(f"/proc/{pid}/cmdline", 'rb') as f:
                    cmdline = f.read().decode(errors='ignore')
                if 'chrome' in cmdline.lower() or 'chromium' in cmdline.lower():
                    kill_pid(pid)
                else:
                    # refrain from killing unrelated process
                    pass
            except Exception:
                # fallback: attempt gentle kill
                kill_pid(pid)
        except Exception:
            pass

    chrome = find_chrome_binary()
    if not chrome:
        return False

    # prefer visible browser for OAuth
    ok = start_chrome_debug(chrome_path=chrome, port=port, user_data_dir=user_data_dir, headless=not prefer_headful)
    return ok
