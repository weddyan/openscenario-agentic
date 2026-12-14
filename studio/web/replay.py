# SPDX-License-Identifier: MPL-2.0

"""Private virtual display for an interactive esmini replay."""

import asyncio
import os
import shutil
import socket
from pathlib import Path

from fastapi import WebSocket, WebSocketDisconnect

NOVNC = Path("/usr/share/novnc")
REPLAYER = Path("/opt/esmini/replayer")
replay_slot = asyncio.Lock()


def available():
    """Report whether the embedded noVNC replay dependencies are installed."""
    return (
        os.getenv("STUDIO_SIMULATOR", "esmini") == "esmini"
        and REPLAYER.is_file()
        and (NOVNC / "core/rfb.js").is_file()
        and all(shutil.which(command) for command in ("Xvfb", "x11vnc"))
    )


async def stream(websocket: WebSocket, directory: Path):
    """Stream one isolated esmini replay through a private virtual display."""
    if replay_slot.locked():
        await websocket.close(code=1013)
        return
    async with replay_slot:
        await websocket.accept()
        processes = []
        client, server = socket.socketpair()
        read_fd, write_fd = os.pipe()
        console = asyncio.subprocess.DEVNULL

        async def start(*command, **kwargs):
            process = await asyncio.create_subprocess_exec(
                *command, stderr=console, **kwargs
            )
            processes.append(process)
            return process

        try:
            async with asyncio.timeout(900):
                await start(
                    "Xvfb",
                    "-displayfd",
                    str(write_fd),
                    "-screen",
                    "0",
                    "1024x576x24",
                    "-nolisten",
                    "tcp",
                    "-noreset",
                    pass_fds=(write_fd,),
                    stdout=console,
                )
                os.close(write_fd)
                write_fd = None
                display = await asyncio.wait_for(
                    asyncio.to_thread(os.read, read_fd, 32), 8
                )
                if not display.strip().isdigit():
                    raise RuntimeError("Display startup failed")
                environment = {
                    **os.environ,
                    "DISPLAY": ":" + display.decode().strip(),
                    "LIBGL_ALWAYS_SOFTWARE": "1",
                }
                player = await start(
                    str(REPLAYER),
                    "--file",
                    "replay.dat",
                    "--path",
                    ".",
                    "--path",
                    "/opt/esmini/resources",
                    "/opt/esmini/resources/models",
                    "--window",
                    "0",
                    "0",
                    "1024",
                    "576",
                    "--aa_mode",
                    "0",
                    "--disable_shadows",
                    "--repeat",
                    "--logfile_path",
                    "/dev/null",
                    env=environment,
                    cwd=directory,
                    stdout=console,
                )
                await start(
                    "x11vnc",
                    "-inetd",
                    "-nopw",
                    "-noxdamage",
                    "-nosel",
                    "-quiet",
                    env=environment,
                    stdin=server,
                    stdout=server,
                )
                server.close()
                client.setblocking(False)
                loop = asyncio.get_running_loop()

                async def to_browser():
                    while data := await loop.sock_recv(client, 65536):
                        await websocket.send_bytes(data)

                async def from_browser():
                    while True:
                        await loop.sock_sendall(
                            client, await websocket.receive_bytes()
                        )

                tasks = [
                    asyncio.create_task(task())
                    for task in (to_browser, from_browser, player.wait)
                ]
                try:
                    done, _ = await asyncio.wait(
                        tasks, return_when=asyncio.FIRST_COMPLETED
                    )
                    for task in done:
                        task.result()
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
        except (OSError, RuntimeError, TimeoutError, WebSocketDisconnect):
            pass
        finally:
            client.close()
            server.close()
            os.close(read_fd)
            if write_fd is not None:
                os.close(write_fd)
            for process in reversed(processes):
                if process.returncode is None:
                    process.kill()
                await process.wait()
            if websocket.client_state.name != "DISCONNECTED":
                await websocket.close()
