
import getpass
import time
import copy
import threading
from datetime import datetime

import requests
from scapy.all import AsyncSniffer, IP, TCP, UDP

from config import API_BASE_URL, NETWORK_INTERFACE
from flow_tracker import FlowTracker
from flow_features import calculate_basic_features


INGEST_ENDPOINT = f"{API_BASE_URL}/live-capture/ingest"

FLOW_IDLE_TIMEOUT = 5
FLOW_MAX_AGE = 30

tracker = FlowTracker()
flow_directions = {}
flow_metadata = {}

tracker_lock = threading.Lock()

token = None
session_id = None
sniffer = None


def capture_packet(packet):
    if IP not in packet:
        return

    if TCP in packet:
        protocol = "TCP"
        transport = packet[TCP]
        header_length = int(packet[IP].ihl * 4) + int(transport.dataofs * 4)
        flags = str(transport.flags)
        window_size = int(transport.window)
        payload_length = len(transport.payload)

    elif UDP in packet:
        protocol = "UDP"
        transport = packet[UDP]
        header_length = int(packet[IP].ihl * 4) + 8
        flags = None
        window_size = 0
        payload_length = len(transport.payload)

    else:
        return

    ip = packet[IP]

    source_ip = ip.src
    destination_ip = ip.dst
    source_port = int(transport.sport)
    destination_port = int(transport.dport)

    forward_tuple = (
        source_ip,
        source_port,
        destination_ip,
        destination_port,
        protocol,
    )

    reverse_tuple = (
        destination_ip,
        destination_port,
        source_ip,
        source_port,
        protocol,
    )

    key = tracker.get_flow_key(
        source_ip,
        source_port,
        destination_ip,
        destination_port,
        protocol,
    )

    timestamp = datetime.now()
    packet_length = len(packet)

    with tracker_lock:
        if key not in flow_directions:
            flow_directions[key] = forward_tuple
            flow_metadata[key] = {
                "source_ip": source_ip,
                "source_port": source_port,
                "destination_ip": destination_ip,
                "destination_port": destination_port,
                "protocol": protocol,
            }

        direction = (
            "forward"
            if forward_tuple == flow_directions[key]
            else "backward"
        )

        tracker.add_packet(
            src_ip=source_ip,
            src_port=source_port,
            dst_ip=destination_ip,
            dst_port=destination_port,
            protocol=protocol,
            packet_length=packet_length,
            timestamp=timestamp,
            direction=direction,
            flags=flags,
            header_length=header_length,
            window_size=window_size,
            payload_length=payload_length,
        )


def send_flow(flow_key, flow, metadata):
    try:
        features = calculate_basic_features(flow)

        if not isinstance(features, dict) or len(features) != 78:
            print(
                f"[SKIPPED] Expected 78 features, "
                f"received {len(features) if isinstance(features, dict) else 'invalid data'}"
            )
            return

        payload = {
            "session_id": session_id,
            "source_ip": metadata["source_ip"],
            "source_port": metadata["source_port"],
            "destination_ip": metadata["destination_ip"],
            "destination_port": metadata["destination_port"],
            "protocol": metadata["protocol"],
            "packet_count": int(
                flow.get("fwd_packets", 0)
                + flow.get("bwd_packets", 0)
            ),
            "features": {
                str(name): float(value)
                for name, value in features.items()
            },
        }

        response = requests.post(
            INGEST_ENDPOINT,
            json=payload,
            headers={
                "Authorization": f"Bearer {token}"
            },
            timeout=30,
        )

        if response.status_code == 200:
            result = response.json()

            print(
                f"[SENT] {metadata['source_ip']} -> "
                f"{metadata['destination_ip']} | "
                f"Prediction: {result.get('prediction')} | "
                f"Confidence: {result.get('confidence')}"
            )

            return True

        print(
            f"[API ERROR] {response.status_code}: "
            f"{response.text}"
        )

    except Exception as error:
        print(f"[FLOW ERROR] {error}")

    return False


def flush_ready_flows(force=False):
    now = datetime.now()
    ready_flows = []

    with tracker_lock:
        for flow_key in list(tracker.get_all_flows().keys()):
            flow = tracker.get_flow(flow_key)

            if not flow:
                continue

            last_time = flow.get("last_time")
            start_time = flow.get("start_time")

            if last_time is None or start_time is None:
                continue

            idle_seconds = (now - last_time).total_seconds()
            age_seconds = (now - start_time).total_seconds()

            if (
                force
                or idle_seconds >= FLOW_IDLE_TIMEOUT
                or age_seconds >= FLOW_MAX_AGE
            ):
                ready_flows.append(
                    (
                        flow_key,
                        copy.deepcopy(flow),
                        flow_metadata.get(flow_key),
                    )
                )

                tracker.remove_flow(flow_key)
                flow_directions.pop(flow_key, None)
                flow_metadata.pop(flow_key, None)

    for flow_key, flow, metadata in ready_flows:
        if metadata:
            send_flow(flow_key, flow, metadata)


def main():
    global token, session_id, sniffer

    print("=" * 55)
    print(" AI-POWERED INTRUSION DETECTION SYSTEM")
    print(" LOCAL WINDOWS PACKET CAPTURE AGENT")
    print("=" * 55)

    token = getpass.getpass(
        "\nPaste your dashboard access token (input hidden): "
    ).strip()

    session_id = input(
        "Enter the LIVE session ID from the dashboard: "
    ).strip()

    if not token or not session_id:
        print("Token and session ID are required.")
        return

    print("\nChecking backend authentication...")

    try:
        response = requests.get(
            f"{API_BASE_URL}/live-capture/status",
            headers={
                "Authorization": f"Bearer {token}"
            },
            timeout=30,
        )

        response.raise_for_status()
        status_data = response.json()

        if status_data.get("status") != "running":
            print("No active LIVE monitoring session found.")
            print("Start Live Monitoring from your dashboard first.")
            return

        if status_data.get("session_id") != session_id:
            print("The entered session ID does not match the active session.")
            return

    except requests.RequestException as error:
        print(f"Backend connection failed: {error}")
        return

    print("Backend connection successful.")
    print("Active session verified.")
    print("Starting local packet capture...")
    print("Press CTRL+C to stop.")

    try:
        sniffer = AsyncSniffer(
            iface=NETWORK_INTERFACE,
            prn=capture_packet,
            store=False,
        )

        sniffer.start()

        while True:
            time.sleep(1)
            flush_ready_flows()

    except KeyboardInterrupt:
        print("\nStopping packet capture...")

    except Exception as error:
        print(f"\nCapture error: {error}")

    finally:
        if sniffer and sniffer.running:
            sniffer.stop()

        flush_ready_flows(force=True)

        print("Local packet capture stopped.")


if __name__ == "__main__":
    main()
