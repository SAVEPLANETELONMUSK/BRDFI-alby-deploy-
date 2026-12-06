
import requests
from datetime import datetime, timezone

API = "https://blockstream.info/api"
HEADERS = {"User-Agent": "BRDFI-Research/2.0"}

def get_json(url):
    response = requests.get(
        url, headers=HEADERS, timeout=30
    )
    response.raise_for_status()
    return response.json()

def analyze_address(address):
    try:
        info = get_json(f"{API}/address/{address}")
        stats = info["chain_stats"]

        funded = stats["funded_txo_sum"]
        spent = stats["spent_txo_sum"]

        print("\n===== BRDFI ANALYZER 2.0 =====")
        print("Address:", address)
        print("Total received:", funded / 1e8, "BTC")
        print("Total spent:", spent / 1e8, "BTC")
        print("Current balance:", (funded - spent) / 1e8, "BTC")
        print("Confirmed transactions:", stats["tx_count"])

        txs = get_json(f"{API}/address/{address}/txs")

        if not txs:
            print("No transactions returned.")
            return

        timestamps = [
            tx["status"]["block_time"]
            for tx in txs
            if tx["status"]["confirmed"]
        ]

        if timestamps:
            first = datetime.fromtimestamp(
                min(timestamps), timezone.utc
            )
            latest = datetime.fromtimestamp(
                max(timestamps), timezone.utc
            )

            print("First observed transaction:", first)
            print("Latest observed transaction:", latest)

            years = (
                datetime.now(timezone.utc) - latest
            ).days / 365.25

            print(f"Time since latest transaction: {years:.2f} years")

        print("\nNote: This endpoint returns only recent transactions.")
        print("Full historical classification requires pagination.")
        print("Inactivity does not prove a wallet is lost.")

    except requests.RequestException as error:
        print("Network/API error:", error)

if __name__ == "__main__":
    address = input("Bitcoin public address: ").strip()
    analyze_address(address)

