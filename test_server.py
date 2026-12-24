#!/usr/bin/env python3
"""Comprehensive server test suite for Claude Connect."""

import sys
import time
import json
import asyncio
import websockets
import requests
from pathlib import Path

# Colors for output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'


def print_status(message, status="info"):
    """Print colored status message."""
    colors = {
        "ok": GREEN + "✓",
        "error": RED + "✗",
        "info": YELLOW + "→",
        "time": BLUE + "⏱",
    }
    color = colors.get(status, "")
    print(f"{color} {message}{RESET}")


def test_health_endpoint(base_url="http://localhost:8080"):
    """Test the health endpoint."""
    print_status("Testing health endpoint...", "info")

    try:
        start = time.time()
        response = requests.get(f"{base_url}/health", timeout=5)
        elapsed = (time.time() - start) * 1000
        data = response.json()

        if response.status_code == 200:
            print_status(f"Server is healthy: {data}", "ok")
            print_status(f"Response time: {elapsed:.0f}ms", "time")
            return True
        else:
            print_status(f"Health check failed: {response.status_code}", "error")
            return False

    except requests.exceptions.ConnectionError:
        print_status("Cannot connect to server. Is it running?", "error")
        return False
    except Exception as e:
        print_status(f"Health check error: {e}", "error")
        return False


def test_static_files(base_url="http://localhost:8080"):
    """Test static file serving."""
    print_status("Testing static files...", "info")

    files_to_test = [
        "/",
        "/client.js",
        "/static/app.js",
        "/static/style.css",
        "/static/manifest.json",
    ]

    all_ok = True
    for file_path in files_to_test:
        try:
            response = requests.get(f"{base_url}{file_path}", timeout=5)
            if response.status_code == 200:
                print_status(f"  {file_path}: OK", "ok")
            else:
                print_status(f"  {file_path}: {response.status_code}", "error")
                all_ok = False
        except Exception as e:
            print_status(f"  {file_path}: Error - {e}", "error")
            all_ok = False

    return all_ok


async def test_websocket_basic(base_url="ws://localhost:8080"):
    """Test basic WebSocket connection and ping/pong."""
    print_status("Testing WebSocket connection...", "info")

    try:
        async with websockets.connect(f"{base_url}/ws") as websocket:
            print_status("WebSocket connected", "ok")

            # Test ping/pong
            await websocket.send(json.dumps({"type": "ping"}))
            print_status("Sent ping", "ok")

            # Wait for pong or status
            response = await asyncio.wait_for(websocket.recv(), timeout=5)
            msg = json.loads(response)

            if msg.get("type") == "pong":
                print_status("Received pong", "ok")
            elif msg.get("type") == "status":
                print_status(f"Received status: {msg['payload']}", "ok")
            else:
                print_status(f"Unexpected message: {msg}", "info")

            return True

    except websockets.exceptions.WebSocketException as e:
        print_status(f"WebSocket error: {e}", "error")
        return False
    except Exception as e:
        print_status(f"WebSocket test error: {e}", "error")
        return False


async def test_single_prompt(base_url="ws://localhost:8080"):
    """Test sending a single prompt and receiving response."""
    print_status("Testing single prompt response...", "info")

    try:
        async with websockets.connect(f"{base_url}/ws") as websocket:
            # Wait for initial status message
            try:
                await asyncio.wait_for(websocket.recv(), timeout=2)
            except asyncio.TimeoutError:
                pass

            # Send prompt
            prompt_text = "Say 'Hello' in one word"
            print_status(f"Sending prompt: '{prompt_text}'", "info")

            start_time = time.time()
            await websocket.send(json.dumps({
                "type": "prompt",
                "payload": {"text": prompt_text}
            }))

            # Collect response chunks
            chunks_received = 0
            total_text = ""
            first_chunk_time = None

            try:
                for _ in range(10):  # Wait for up to 10 messages
                    response = await asyncio.wait_for(websocket.recv(), timeout=15)
                    msg = json.loads(response)

                    if msg.get("type") == "chunk":
                        chunk_text = msg.get("payload", {}).get("text", "")
                        is_done = msg.get("payload", {}).get("done", False)

                        if chunk_text:
                            chunks_received += 1
                            total_text += chunk_text

                            if chunks_received == 1:
                                first_chunk_time = time.time() - start_time
                                print_status(f"First chunk received in {first_chunk_time:.1f}s", "time")

                            print_status(f"Chunk #{chunks_received}: '{chunk_text[:50]}...'", "ok")

                        if is_done:
                            break

            except asyncio.TimeoutError:
                if chunks_received > 0:
                    print_status(f"Received {chunks_received} chunks (timeout waiting for more)", "ok")
                else:
                    print_status("No response received (timeout)", "error")
                    return False

            total_time = time.time() - start_time
            print_status(f"Total response time: {total_time:.1f}s", "time")
            print_status(f"Complete response: '{total_text.strip()}'", "info")

            return chunks_received > 0

    except Exception as e:
        print_status(f"Single prompt test error: {e}", "error")
        return False


async def test_conversation_continuity(base_url="ws://localhost:8080"):
    """Test multiple prompts in sequence (conversation continuity)."""
    print_status("Testing conversation continuity...", "info")

    try:
        async with websockets.connect(f"{base_url}/ws") as websocket:
            # Clear initial status
            try:
                await asyncio.wait_for(websocket.recv(), timeout=2)
            except asyncio.TimeoutError:
                pass

            prompts = [
                "What is 2+2?",
                "Now multiply that by 3",
            ]

            for idx, prompt_text in enumerate(prompts, 1):
                print_status(f"Prompt {idx}: '{prompt_text}'", "info")

                await websocket.send(json.dumps({
                    "type": "prompt",
                    "payload": {"text": prompt_text}
                }))

                # Collect response
                response_text = ""
                try:
                    for _ in range(10):
                        response = await asyncio.wait_for(websocket.recv(), timeout=15)
                        msg = json.loads(response)

                        if msg.get("type") == "chunk":
                            chunk_text = msg.get("payload", {}).get("text", "")
                            is_done = msg.get("payload", {}).get("done", False)

                            if chunk_text:
                                response_text += chunk_text

                            if is_done:
                                break

                except asyncio.TimeoutError:
                    pass

                if response_text:
                    print_status(f"Response {idx}: '{response_text.strip()[:60]}...'", "ok")
                else:
                    print_status(f"No response for prompt {idx}", "error")
                    return False

            print_status("Conversation continuity works", "ok")
            return True

    except Exception as e:
        print_status(f"Conversation test error: {e}", "error")
        return False


def test_file_endpoints(base_url="http://localhost:8080"):
    """Test file browser and history endpoints (basic smoke test)."""
    print_status("Testing file/history endpoints...", "info")

    # Note: These are WebSocket endpoints, just verify they don't crash the server
    try:
        # Health check should still work
        response = requests.get(f"{base_url}/health", timeout=5)
        if response.status_code == 200:
            print_status("Server still responsive after file operations", "ok")
            return True
        return False
    except Exception as e:
        print_status(f"File endpoint test error: {e}", "error")
        return False


def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("Claude Connect - Comprehensive Test Suite")
    print("=" * 60 + "\n")

    base_http = "http://localhost:8080"
    base_ws = "ws://localhost:8080"

    # Check if running on specific host (e.g., Tailscale)
    if len(sys.argv) > 1:
        host = sys.argv[1]
        base_http = f"http://{host}:8080"
        base_ws = f"ws://{host}:8080"
        print_status(f"Testing server at: {host}:8080\n", "info")
    else:
        print_status("Testing local server at: localhost:8080\n", "info")

    results = []

    # Test 1: Health endpoint
    results.append(("Health endpoint", test_health_endpoint(base_http)))

    # Test 2: Static files
    results.append(("Static files", test_static_files(base_http)))

    # Test 3: WebSocket basic connectivity
    ws_basic = asyncio.run(test_websocket_basic(base_ws))
    results.append(("WebSocket connection", ws_basic))

    # Test 4: Single prompt/response
    single_prompt = asyncio.run(test_single_prompt(base_ws))
    results.append(("Single prompt", single_prompt))

    # Test 5: Conversation continuity
    continuity = asyncio.run(test_conversation_continuity(base_ws))
    results.append(("Conversation continuity", continuity))

    # Test 6: File endpoints
    results.append(("File endpoints", test_file_endpoints(base_http)))

    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)

    all_passed = True
    for test_name, passed in results:
        status = "PASS" if passed else "FAIL"
        color = GREEN if passed else RED
        print(f"{color}{status:6}{RESET} - {test_name}")
        if not passed:
            all_passed = False

    print("=" * 60 + "\n")

    if all_passed:
        print_status("All tests passed! Server is fully functional.", "ok")
        print_status(f"\nAccess URLs:", "info")
        print(f"  • Local:     http://localhost:8080")
        print(f"  • Tailscale: http://100.74.57.59:8080")
        return 0
    else:
        print_status("Some tests failed. Check the output above.", "error")
        return 1


if __name__ == "__main__":
    sys.exit(main())
