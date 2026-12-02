from datetime import datetime

if __name__ == "__main__":
    now = datetime.now().astimezone()
    print(now.strftime("%Y-%m-%d %H:%M:%S %Z (UTC%z)"))
