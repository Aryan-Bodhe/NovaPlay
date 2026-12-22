import sys
import vlc
from pathlib import Path
from PyQt6.QtCore import QObject, pyqtSignal
from exceptions.vlc_engine import VLCEngineException
from models.audio_subtitles import AudioTrack, Subtitle
from config.player import VOL_MAX

def vlc_safe(error_msg: str = "VLC error."):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                raise VLCEngineException(error_msg) from e
        return wrapper
    return decorator

class VLCEngine(QObject):

    time_changed = pyqtSignal(int, int)  # current_ms, length_ms
    state_changed = pyqtSignal(bool)     # is_playing (True/False)
    media_ended = pyqtSignal()           # Fired when the video finishes

    def __init__(self):
        super().__init__()
        vlc_args = [
            "--no-xlib",
        ]
        self._vlc_instance = vlc.Instance(*vlc_args)
        self.player = self._vlc_instance.media_player_new()
        self.media_name : str = None
        self._vlc_events = self.player.event_manager()
        self._volume : int = 80
        self._media_length = 0

        # Attach to VLC events
        self._event_manager = self.player.event_manager()
        self._event_manager.event_attach(vlc.EventType.MediaPlayerTimeChanged, self._on_vlc_time_changed)
        self._event_manager.event_attach(vlc.EventType.MediaPlayerEndReached, self._on_vlc_end)

    @vlc_safe("Failed to load media.")
    def load_media(self, path: Path):
        media = self._vlc_instance.media_new(str(path))
        self.player.set_media(media)

        # self._media_length = self.get_media_length()
        print(f"Media length = {self._media_length}")

    def attach_window(self, win_id: int):
        """Bind VLC's video output to a PyQt widget's winId."""
        if sys.platform.startswith("linux"):
            self.player.set_xwindow(win_id)
        elif sys.platform == "win32":
            self.player.set_hwnd(win_id)
        elif sys.platform == "darwin":
            self.player.set_nsobject(win_id)


    # ========================================
    # Getters
    # ========================================

    @vlc_safe(error_msg="Failed to get current seek position.")
    def get_current_seek(self):
        return self.player.get_time()


    @vlc_safe(error_msg="Failed to get volume.")
    def get_volume(self):
        volume = self.player.audio_get_volume()
        if volume == -1:
            raise VLCEngineException("Failed to get volume")
        return volume


    @vlc_safe(error_msg="Failed to get current subtitle.")
    def get_current_subtitle(self):
        if not self.player.get_media():
            raise VLCEngineException("No media loaded")

        spu = self.player.video_get_spu()
        if spu == -1:
            return None  # no subtitle selected (this is valid)

        return spu


    @vlc_safe(error_msg="Failed to get subtitles list.")
    def get_subtitles_list(self):
        sub_list: list[Subtitle] = []
        subs = self.player.video_get_spu_description()

        if not subs:
            return []
        
        for s in subs:
            if hasattr(s, "id") and hasattr(s, "name"):
                sid, name = s.id, s.name
            elif isinstance(s, (tuple, list)) and len(s) >= 2:
                sid, name = s[0], s[1]
            else:
                continue

            # Validate id
            if not isinstance(sid, int):
                continue

            if isinstance(name, bytes):
                name = name.decode("utf-8", errors="replace")
            elif not isinstance(name, str):
                name = str(name)

            sub_list.append(Subtitle(id=sid, name=name))

        return sub_list
        

    @vlc_safe(error_msg="Failed to get audio track list.")
    def get_audio_track_list(self) -> list:
        audio_list: list[AudioTrack] = []
        tracks = self.player.audio_get_track_description()

        if not tracks:
            return []
        
        for t in tracks:
            if hasattr(t, "id") and hasattr(t, "name"):
                tid, name = t.id, t.name
            elif isinstance(t, (tuple, list)) and len(t) >= 2:
                tid, name = t[0], t[1]
            else:
                continue

            # Validate id
            if not isinstance(tid, int):
                continue

            if isinstance(name, bytes):
                name = name.decode("utf-8", errors="replace")
            elif not isinstance(name, str):
                name = str(name)
            
            audio_list.append(AudioTrack(id=tid, name=name))
        
        return audio_list
    

    @vlc_safe(error_msg="Failed to get audio delay.")
    def get_audio_delay(self):
        delay = self.player.audio_get_delay()  # in us
        return delay // 1000 
        

    @vlc_safe(error_msg="Failed to get media length.")
    def get_media_length(self):
        length = self.player.get_length()  # in ms
        if length == -1:
            raise VLCEngineException()
        return int(length // 1000)
    

    @vlc_safe(error_msg="Failed to get play rate.")
    def get_play_rate(self):
        return self.player.get_rate()


    @vlc_safe(error_msg="Failed to get playing state.")
    def is_playing(self) -> bool:
        return self.player.is_playing() == 1
        

    # ========================================
    # Setters
    # ========================================

    # ───────────── Video ─────────────
    @vlc_safe(error_msg="Failed to start video playback.")
    def play(self):
        self.player.play()


    @vlc_safe(error_msg="Failed to pause playback.")
    def pause(self):
        if self.player.is_playing():
            self.player.pause()


    @vlc_safe(error_msg="Failed to stop playback.")
    def stop(self):
        # if self.player.is_playing():
        self.player.stop()
        

    @vlc_safe(error_msg="Failed to seek to position.")
    def seek(self, time_ms: int):
        """Seek to a specific time in milliseconds."""
        if self.player.get_media():
            self.player.set_time(time_ms)


    @vlc_safe(error_msg="Failed to set play rate.")
    def set_play_rate(self, rate: float):
        """Set the playback rate (e.g., 1.0 for normal, 2.0 for 2x)."""
        if self.player.get_media():
            self.player.set_rate(rate)


    # ───────────── Audio ─────────────

    @vlc_safe(error_msg="Failed to mute audio.")
    def mute(self):
        self._volume = self.player.audio_get_volume()
        self.player.audio_set_volume(0)
        

    @vlc_safe(error_msg="Failed to unmute audio.")
    def unmute(self):
        self.player.audio_set_volume(self._volume)
        

    @vlc_safe(error_msg="Failed to set volume.")
    def set_volume(self, volume: int):
        """Set volume level (0-100)."""
        if 0 <= volume <= VOL_MAX:
            self._volume = volume
            self.player.audio_set_volume(volume)


    @vlc_safe(error_msg="Failed to set audio track.")
    def set_audio_track(self, track_id: int):
        """Set the active audio track by ID."""
        if self.player.get_media():
            self.player.audio_set_track(track_id)


    @vlc_safe(error_msg="Failed to set audio delay.")
    def set_audio_delay(self, delay_ms: int):
        """Set audio delay in milliseconds."""
        if self.player.get_media():
            self.player.audio_set_delay(delay_ms * 1000)  # Convert ms to us


    # ───────────── Subtitles ─────────────

    @vlc_safe(error_msg="Failed to set subtitle.")
    def set_subtitle(self, subtitle_id: int = -1):
        """Set the active subtitle track. ID -1 to disable subtitles."""
        if self.player.get_media():
            self.player.video_set_spu(subtitle_id)

    @vlc_safe(error_msg="Failed to load external subtitle file.")
    def load_external_subtitle(self, file_path: str):
        """Loads an external subtitle file (like .srt) into the active player."""
        if self.player.get_media():
            # 1. Convert the raw OS path to a proper URI (e.g., file:///C:/...)
            # VLC strictly expects URIs and can crash if given a raw string path.
            file_uri = Path(file_path).as_uri()
            
            # 2. Use add_slave instead of video_set_subtitle_file.
            # vlc.MediaSlaveType.subtitle specifies the type of track.
            # True tells VLC to immediately select and display this track.
            result = self.player.add_slave(
                vlc.MediaSlaveType.subtitle,
                file_uri,
                True
            )
            
            # add_slave returns 0 on success and -1 on failure.
            if result == -1:
                raise RuntimeError(f"VLC failed to load the subtitle file: {file_path}")
        


    @vlc_safe(error_msg="Failed to set subtitle delay.")
    def set_subtitle_delay(self, delay_ms: int):
        """Set subtitle delay in milliseconds."""
        if self.player.get_media():
            self.player.video_set_spu_delay(delay_ms * 1000)  # Convert ms to us

    # ───────────── Others ─────────────

    def _on_vlc_time_changed(self, event):
        # This event fires on a background thread! 
        # Since VLCEngine is a QObject, emitting this signal is thread-safe.
        current_ms = event.u.new_time
        length_ms = self.player.get_length()
        self.time_changed.emit(current_ms, length_ms)


    def _on_vlc_end(self, event):
        self.media_ended.emit()