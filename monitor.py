import time

import config
import notify
import sensors


def main():
    state = notify.load_state()
    now = time.time()
    cooldown_sec = config.COOLDOWN_MINUTES * 60

    checks = {
        "seismic": sensors.check_seismic(),
        "adsb": sensors.check_military_flights(),
        "ioda": sensors.check_cuba_internet(),
    }
    market_snapshot = sensors.get_polymarket_odds()
    print(f"[Polymarket]\n{market_snapshot}")

    active = {k: v for k, v in checks.items() if v is not None}
    if not active:
        print("All clear — no alerts triggered.")
        return

    severity = "CRITICAL" if len(active) >= 2 else "WATCH"

    # Suppress repeat WATCH alerts within cooldown, but never suppress CRITICAL
    if severity == "CRITICAL":
        to_send = active
    else:
        to_send = {
            k: v for k, v in active.items()
            if (now - state.get(k, 0)) >= cooldown_sec
        }

    if not to_send:
        print(f"[Cooldown] Suppressed repeat alert(s) for {list(active.keys())} (within {config.COOLDOWN_MINUTES}m).")
        return

    notify.send_email(severity, to_send, market_snapshot)

    for k in to_send:
        state[k] = now
    notify.save_state(state)


if __name__ == "__main__":
    main()