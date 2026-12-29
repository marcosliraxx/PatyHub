"""One authenticated viewer. Only existing redacted Playwright frames are eligible."""
import asyncio
import io
import threading
from fractions import Fraction
from .browser_stream import gate

class Live:
    def __init__(self,dashboard):
        self.dashboard=dashboard
        self.loop=asyncio.new_event_loop()
        self.thread=threading.Thread(target=self.loop.run_forever,daemon=True)
        self.thread.start()
        self.peer=None
        self.lock=threading.Lock()

    def offer(self,sdp,digest):
        with self.lock:
            future=asyncio.run_coroutine_threadsafe(self.connect(sdp,digest),self.loop)
            try:return future.result(timeout=9)
            except Exception:
                future.cancel()
                raise

    async def connect(self,sdp,digest):
        from aiortc import RTCPeerConnection,RTCConfiguration,RTCSessionDescription,VideoStreamTrack
        from PIL import Image
        from av import VideoFrame
        hub=self.dashboard
        if self.peer:await self.peer.close()
        peer=RTCPeerConnection(RTCConfiguration(iceServers=[]))
        self.peer=peer
        class Track(VideoStreamTrack):
            ticks=0
            async def recv(self):
                await asyncio.sleep(.2)
                raw=None
                with hub.lock:
                    rec=hub._record()
                    valid=rec.get("enabled") and rec.get("browser_preview") and any(
                        s.get("digest")==digest and s.get("expires",0)>hub.clock() for s in rec.get("sessions",[]))
                    if valid and not gate.blind and hub._preview_metadata(rec):
                        raw=hub.preview[3]
                if not valid:
                    asyncio.create_task(peer.close())
                image=Image.new("RGB",(960,540),"#101b2c")
                if raw:
                    with Image.open(io.BytesIO(raw)) as pic:
                        pic.thumbnail(image.size)
                        if not gate.blind:image.paste(pic,((960-pic.width)//2,(540-pic.height)//2))
                frame=VideoFrame.from_image(image)
                frame.pts=self.ticks
                frame.time_base=Fraction(1,5)
                self.ticks+=1
                return frame
        try:
            await peer.setRemoteDescription(RTCSessionDescription(sdp=sdp,type="offer"))
            peer.addTrack(Track())
            await peer.setLocalDescription(await peer.createAnswer())
            return dict(type="answer",sdp=peer.localDescription.sdp)
        except BaseException:
            await peer.close()
            raise

    def close(self):
        try:
            if self.peer:asyncio.run_coroutine_threadsafe(self.peer.close(),self.loop).result(timeout=3)
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join(2)
            if not self.thread.is_alive():self.loop.close()
