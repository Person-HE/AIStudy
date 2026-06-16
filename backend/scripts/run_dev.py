import subprocess
import sys

def main():
    print("Starting MOJI AI Study Backend...")
    subprocess.run([
        sys.executable, "-m", "uvicorn",
        "app.main:app",
        "--host", "0.0.0.0",
        "--port", "8000",
        "--reload",
    ])

if __name__ == "__main__":
    main()
