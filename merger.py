import tkinter as tk
from tkinter import filedialog, ttk, messagebox
import ffmpeg
import json
import os
import subprocess
import threading
import shlex # For safely splitting command strings if needed

# --- Configuration ---
SETTINGS_FILE = "merger_settings.json"
FFMPEG_PATH = "ffmpeg" # Assumes ffmpeg is in PATH. Change if it's elsewhere.
FFPROBE_PATH = "ffprobe" # Assumes ffprobe is in PATH.

# --- Helper Functions ---
def check_ffmpeg():
    """Checks if ffmpeg and ffprobe are accessible."""
    try:
        subprocess.run([FFMPEG_PATH, "-version"], capture_output=True, check=True, startupinfo=get_startup_info())
        subprocess.run([FFPROBE_PATH, "-version"], capture_output=True, check=True, startupinfo=get_startup_info())
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        messagebox.showerror("FFmpeg Error",
                             "FFmpeg or FFprobe not found. Please ensure they are installed and in your system's PATH.")
        return False

def get_startup_info():
    """Hides the console window for subprocess on Windows."""
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        return startupinfo
    return None

# --- Main Application Class ---
class AudioVideoMergerApp:
    def __init__(self, root_window):
        self.root = root_window
        self.root.title("Audio/Video Merger & Converter")
        self.root.geometry("700x650")

        self.input_files = [] # Store full paths

        # --- Default Settings ---
        self.default_settings = {
            "output_path": os.path.join(os.path.expanduser("~"), "merged_output.mp4"),
            "output_format": "mp4",
            "video_quality": "Medium", # CRF based for H264/H265
            "audio_quality": "192k",   # Bitrate based
            "last_files": []
        }
        self.settings = self.load_settings()

        # --- UI Elements ---
        self.create_widgets()
        self.populate_ui_from_settings()

        # Check for ffmpeg on startup
        if not check_ffmpeg():
            self.root.destroy() # Close app if ffmpeg is not found
            return


    def create_widgets(self):
        # --- Input Files Frame ---
        input_frame = ttk.LabelFrame(self.root, text="Input Files")
        input_frame.pack(padx=10, pady=10, fill="x")

        self.file_listbox = tk.Listbox(input_frame, selectmode=tk.SINGLE, height=8)
        self.file_listbox.pack(side=tk.LEFT, fill="both", expand=True, padx=5, pady=5)

        scrollbar = ttk.Scrollbar(input_frame, orient=tk.VERTICAL, command=self.file_listbox.yview)
        scrollbar.pack(side=tk.LEFT, fill="y")
        self.file_listbox.config(yscrollcommand=scrollbar.set)

        button_frame_input = ttk.Frame(input_frame)
        button_frame_input.pack(side=tk.LEFT, padx=5)

        ttk.Button(button_frame_input, text="Add File(s)", command=self.add_files).pack(fill="x", pady=2)
        ttk.Button(button_frame_input, text="Remove Selected", command=self.remove_selected_file).pack(fill="x", pady=2)
        ttk.Button(button_frame_input, text="Move Up", command=self.move_file_up).pack(fill="x", pady=2)
        ttk.Button(button_frame_input, text="Move Down", command=self.move_file_down).pack(fill="x", pady=2)
        ttk.Button(button_frame_input, text="Clear All", command=self.clear_all_files).pack(fill="x", pady=2)

        # --- Output Settings Frame ---
        output_frame = ttk.LabelFrame(self.root, text="Output Settings")
        output_frame.pack(padx=10, pady=10, fill="x")

        # Output Path
        ttk.Label(output_frame, text="Output File:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.output_path_var = tk.StringVar()
        self.output_path_entry = ttk.Entry(output_frame, textvariable=self.output_path_var, width=60)
        self.output_path_entry.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        ttk.Button(output_frame, text="Browse...", command=self.browse_output_path).grid(row=0, column=2, padx=5, pady=5)

        # Output Format
        ttk.Label(output_frame, text="Output Format:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.output_format_var = tk.StringVar()
        self.output_format_combo = ttk.Combobox(output_frame, textvariable=self.output_format_var,
                                                values=["mp4", "mkv", "mov", "avi",  # Video
                                                        "webm", "flv", # More video
                                                        "mp3", "wav", "aac", "ogg", "flac"], # Audio
                                                state="readonly")
        self.output_format_combo.grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        self.output_format_combo.bind("<<ComboboxSelected>>", self.update_quality_options)


        # Video Quality (relevant for video output formats)
        ttk.Label(output_frame, text="Video Quality:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.video_quality_var = tk.StringVar()
        self.video_quality_options = ["Source (Stream Copy if possible)", "Very High (CRF 17)", "High (CRF 20)", "Medium (CRF 23)", "Low (CRF 28)", "Very Low (CRF 32)"]
        self.video_quality_combo = ttk.Combobox(output_frame, textvariable=self.video_quality_var,
                                                values=self.video_quality_options, state="readonly")
        self.video_quality_combo.grid(row=2, column=1, padx=5, pady=5, sticky="ew")

        # Audio Quality
        ttk.Label(output_frame, text="Audio Quality:").grid(row=3, column=0, padx=5, pady=5, sticky="w")
        self.audio_quality_var = tk.StringVar()
        self.audio_quality_options_video = ["Source (Stream Copy if possible)", "320k", "256k", "192k", "128k", "96k", "64k"]
        self.audio_quality_options_audio = ["Source (Lossless if possible)", "VBR 0 (Best MP3)", "VBR 2 (High MP3)", "VBR 4 (Medium MP3)", "320k", "256k", "192k", "128k"] # For dedicated audio output

        self.audio_quality_combo = ttk.Combobox(output_frame, textvariable=self.audio_quality_var,
                                                values=self.audio_quality_options_video, state="readonly") # Default to video options
        self.audio_quality_combo.grid(row=3, column=1, padx=5, pady=5, sticky="ew")

        output_frame.columnconfigure(1, weight=1) # Make entry and comboboxes expand

        # --- Action Frame ---
        action_frame = ttk.Frame(self.root)
        action_frame.pack(padx=10, pady=10, fill="x")

        self.merge_button = ttk.Button(action_frame, text="Start Merging / Converting", command=self.start_merge_thread)
        self.merge_button.pack(side=tk.RIGHT, padx=5, pady=5)
        
        self.progress_var = tk.DoubleVar()
        self.progressbar = ttk.Progressbar(action_frame, orient=tk.HORIZONTAL, length=200, mode='determinate', variable=self.progress_var)
        self.progressbar.pack(side=tk.LEFT, fill="x", expand=True, padx=5, pady=5)


        # --- Log/Status Area ---
        log_frame = ttk.LabelFrame(self.root, text="Log")
        log_frame.pack(padx=10, pady=10, fill="both", expand=True)

        self.log_text = tk.Text(log_frame, height=10, wrap=tk.WORD, state=tk.DISABLED)
        self.log_text.pack(fill="both", expand=True, padx=5, pady=5)
        log_scrollbar = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        log_scrollbar.pack(side=tk.RIGHT, fill="y")
        self.log_text.config(yscrollcommand=log_scrollbar.set)

        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def log_message(self, message):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        self.root.update_idletasks() # Ensure GUI updates

    def update_quality_options(self, event=None):
        selected_format = self.output_format_var.get()
        audio_formats = ["mp3", "wav", "aac", "ogg", "flac"]

        if selected_format in audio_formats:
            self.video_quality_combo.config(state=tk.DISABLED)
            self.audio_quality_combo.config(values=self.audio_quality_options_audio, state="readonly")
            if self.audio_quality_var.get() not in self.audio_quality_options_audio:
                 self.audio_quality_combo.current(2) # Default to VBR 2 for audio
        else: # Video format
            self.video_quality_combo.config(state="readonly")
            self.audio_quality_combo.config(values=self.audio_quality_options_video, state="readonly")
            if self.audio_quality_var.get() not in self.audio_quality_options_video:
                self.audio_quality_combo.current(3) # Default to 192k for video
        
        # Auto-suggest extension
        current_path = self.output_path_var.get()
        if current_path:
            name, _ = os.path.splitext(current_path)
            self.output_path_var.set(f"{name}.{selected_format}")


    def load_settings(self):
        try:
            with open(SETTINGS_FILE, 'r') as f:
                loaded = json.load(f)
                # Ensure all keys from default_settings are present
                for key, value in self.default_settings.items():
                    if key not in loaded:
                        loaded[key] = value
                return loaded
        except FileNotFoundError:
            return self.default_settings.copy()
        except json.JSONDecodeError:
            messagebox.showwarning("Settings Error", "Could not load settings, using defaults.")
            return self.default_settings.copy()

    def save_settings(self):
        current_settings = {
            "output_path": self.output_path_var.get(),
            "output_format": self.output_format_var.get(),
            "video_quality": self.video_quality_var.get(),
            "audio_quality": self.audio_quality_var.get(),
            "last_files": self.input_files # Save the list of full paths
        }
        try:
            with open(SETTINGS_FILE, 'w') as f:
                json.dump(current_settings, f, indent=4)
        except IOError:
            messagebox.showwarning("Settings Error", "Could not save settings.")


    def populate_ui_from_settings(self):
        self.output_path_var.set(self.settings.get("output_path", self.default_settings["output_path"]))
        self.output_format_var.set(self.settings.get("output_format", self.default_settings["output_format"]))
        
        # Set video quality, ensure it's a valid option
        vq = self.settings.get("video_quality", self.default_settings["video_quality"])
        if vq in self.video_quality_options:
            self.video_quality_var.set(vq)
        else:
            self.video_quality_combo.current(3) # Medium        # Set audio quality based on whether format is audio-only or video
        self.update_quality_options() # This sets the correct list of audio qualities
        aq = self.settings.get("audio_quality", self.default_settings["audio_quality"])
        current_audio_options = self.audio_quality_combo.cget('values')
        if aq in current_audio_options:
            self.audio_quality_var.set(aq)
        else:
            if self.output_format_var.get() in ["mp3", "wav", "aac", "ogg", "flac"]:
                 self.audio_quality_combo.current(2) # VBR 2 default for audio
            else:
                 self.audio_quality_combo.current(3) # 192k default for video

        self.input_files = self.settings.get("last_files", [])
        self.update_file_listbox()

    def on_closing(self):
        self.save_settings()
        self.root.destroy()

    def add_files(self):
        files = filedialog.askopenfilenames(
            title="Select Audio/Video Files",
            filetypes=(("All Media Files", "*.mp4 *.mkv *.mov *.avi *.webm *.flv *.ts *.mp3 *.wav *.aac *.ogg *.flac"),
                       ("Video Files", "*.mp4 *.mkv *.mov *.avi *.webm *.flv *.ts"),
                       ("Audio Files", "*.mp3 *.wav *.aac *.ogg *.flac"),
                       ("All files", "*.*"))
        )
        if files:
            for f_path in files:
                if f_path not in self.input_files: # Avoid duplicates
                    self.input_files.append(f_path)
            self.update_file_listbox()

    def remove_selected_file(self):
        selected_indices = self.file_listbox.curselection()
        if not selected_indices:
            return
        
        # Remove from bottom to top to maintain correct indices
        for index in sorted(selected_indices, reverse=True):
            del self.input_files[index]
        self.update_file_listbox()

    def clear_all_files(self):
        self.input_files.clear()
        self.update_file_listbox()

    def move_file_up(self):
        selected_indices = self.file_listbox.curselection()
        if not selected_indices:
            return
        idx = selected_indices[0]
        if idx > 0:
            self.input_files[idx], self.input_files[idx-1] = self.input_files[idx-1], self.input_files[idx]
            self.update_file_listbox()
            self.file_listbox.selection_set(idx-1)
            self.file_listbox.activate(idx-1)

    def move_file_down(self):
        selected_indices = self.file_listbox.curselection()
        if not selected_indices:
            return
        idx = selected_indices[0]
        if idx < len(self.input_files) - 1:
            self.input_files[idx], self.input_files[idx+1] = self.input_files[idx+1], self.input_files[idx]
            self.update_file_listbox()
            self.file_listbox.selection_set(idx+1)
            self.file_listbox.activate(idx+1)


    def update_file_listbox(self):
        self.file_listbox.delete(0, tk.END)
        for f_path in self.input_files:
            self.file_listbox.insert(tk.END, os.path.basename(f_path)) # Show only filename

    def browse_output_path(self):
        # Suggest filename based on current format
        selected_format = self.output_format_var.get()
        default_ext = f".{selected_format}"
        
        file_types = [
            (f"{selected_format.upper()} files", f"*.{selected_format}"),
            ("All files", "*.*")
        ]
        
        initial_dir = os.path.dirname(self.output_path_var.get())
        if not os.path.isdir(initial_dir):
            initial_dir = os.path.expanduser("~")

        initial_file = os.path.basename(self.output_path_var.get())

        filepath = filedialog.asksaveasfilename(
            title="Save Output File As",
            initialdir=initial_dir,
            initialfile=initial_file,
            defaultextension=default_ext,
            filetypes=file_types
        )
        if filepath:
            # Ensure correct extension if user typed something else
            name, ext = os.path.splitext(filepath)
            if ext.lower() != default_ext.lower():
                filepath = name + default_ext
            self.output_path_var.set(filepath)

    def start_merge_thread(self):
        if not self.input_files:
            messagebox.showerror("Error", "No input files selected.")
            return
        
        if not self.output_path_var.get():
            messagebox.showerror("Error", "Output path not specified.")
            return
            
        output_dir = os.path.dirname(self.output_path_var.get())
        if output_dir and not os.path.exists(output_dir):
            try:
                os.makedirs(output_dir, exist_ok=True)
            except OSError as e:
                messagebox.showerror("Error", f"Could not create output directory: {e}")
                return

        self.merge_button.config(state=tk.DISABLED)
        self.progressbar.config(mode='indeterminate') # For unknown duration
        self.progressbar.start()
        self.log_message("Starting process...")

        # Run ffmpeg in a separate thread to keep GUI responsive
        thread = threading.Thread(target=self.execute_ffmpeg_merge, daemon=True)
        thread.start()

    def execute_ffmpeg_merge(self):
        """
        This function will run in a separate thread.
        It prepares and executes the FFmpeg command.
        """
        output_filepath = self.output_path_var.get()
        output_format = self.output_format_var.get()
        video_quality_str = self.video_quality_var.get()
        audio_quality_str = self.audio_quality_var.get()

        is_audio_only_output = output_format in ["mp3", "wav", "aac", "ogg", "flac"]
        
        ffmpeg_inputs = [ffmpeg.input(f) for f in self.input_files]
        
        # --- Build FFmpeg arguments ---
        ffmpeg_global_args = ['-hide_banner', '-y'] # -y to overwrite output without asking
        output_params = {}

        # Video settings (if not audio-only output)
        if not is_audio_only_output:
            output_params['vcodec'] = 'libx264' # Default, can be changed based on format
            if output_format == 'webm':
                output_params['vcodec'] = 'libvpx-vp9'
            elif output_format == 'mov' or output_format == 'mp4': # ProRes for MOV can be an option but needs specific ffmpeg build
                 pass # libx264 is fine for mp4/mov

            if "Source (Stream Copy" in video_quality_str:
                output_params['vcodec'] = 'copy'
            elif "Very High" in video_quality_str: # H.264 CRF
                output_params['crf'] = 17
            elif "High" in video_quality_str:
                output_params['crf'] = 20
            elif "Medium" in video_quality_str:
                output_params['crf'] = 23
            elif "Low" in video_quality_str:
                output_params['crf'] = 28
            elif "Very Low" in video_quality_str:
                output_params['crf'] = 32
            
            if output_params.get('vcodec') != 'copy':
                 output_params['preset'] = 'medium' # Encoding speed/compression ratio trade-off
                 output_params['pix_fmt'] = 'yuv420p' # For broad compatibility

        # Audio settings
        if output_format == 'mp3':
            output_params['acodec'] = 'libmp3lame'
            if "Source" in audio_quality_str or "VBR" in audio_quality_str: # Map VBR settings for MP3
                if "VBR 0" in audio_quality_str: output_params['q:a'] = 0
                elif "VBR 2" in audio_quality_str: output_params['q:a'] = 2
                elif "VBR 4" in audio_quality_str: output_params['q:a'] = 4
                else: output_params['q:a'] = 2 # Default VBR
            else: # Bitrate
                output_params['b:a'] = audio_quality_str
        elif output_format == 'aac' or (not is_audio_only_output and output_format not in ['wav', 'flac']): # Default aac for most video containers
            output_params['acodec'] = 'aac'
            if "Source (Stream Copy" in audio_quality_str:
                output_params['acodec'] = 'copy'
            else:
                output_params['b:a'] = audio_quality_str # AAC uses bitrate by default
        elif output_format == 'wav':
            output_params['acodec'] = 'pcm_s16le' # Standard WAV
        elif output_format == 'flac':
            output_params['acodec'] = 'flac'
        elif output_format == 'ogg': # Vorbis for ogg
            output_params['acodec'] = 'libvorbis'
            if "Source" in audio_quality_str : # Map VBR settings for Vorbis (q:a 0-10)
                 output_params['q:a'] = 5 # Good default for Vorbis
            elif "VBR 0" in audio_quality_str: output_params['q:a'] = 9 # q:a is higher for better quality in vorbis
            elif "VBR 2" in audio_quality_str: output_params['q:a'] = 7
            elif "VBR 4" in audio_quality_str: output_params['q:a'] = 5
            else: # Bitrate
                output_params['b:a'] = audio_quality_str
        else: # Default for video formats if not specified
            if "Source (Stream Copy" in audio_quality_str:
                 output_params['acodec'] = 'copy'
            else:
                 output_params['acodec'] = 'aac' # Good default
                 output_params['b:a'] = audio_quality_str


        # --- Concatenation Logic ---
        # The concat filter is generally the most robust for different formats/codecs.
        # It re-encodes, so 'copy' codec options will be overridden by concat's re-encoding.
        # To allow 'copy' we'd need to check if all inputs are compatible for concat demuxer, which is more complex.
        # For this app, we'll prioritize robustness with the concat filter.
        # If 'copy' is selected for a stream, but concat requires re-encoding, ffmpeg-python handles it.
        
        try:
            self.log_message(f"Output parameters: {output_params}")

            if len(ffmpeg_inputs) == 1: # Single file conversion
                self.log_message("Single file selected. Performing conversion...")
                stream = ffmpeg_inputs[0]
                if is_audio_only_output:
                    if 'vcodec' in output_params: del output_params['vcodec'] # No video for audio output
                    # Ensure we select only audio stream
                    process = (
                        ffmpeg
                        .output(stream.audio, output_filepath, **output_params)
                        .global_args(*ffmpeg_global_args)
                        .overwrite_output()
                    )
                else:
                    # For video output, take both video and audio if available
                    process = (
                        ffmpeg
                        .output(stream, output_filepath, **output_params)
                        .global_args(*ffmpeg_global_args)
                        .overwrite_output()
                    )

            else: # Multiple files - concatenation
                self.log_message(f"Multiple files selected ({len(ffmpeg_inputs)}). Performing concatenation...")
                
                # Prepare streams for concat filter.
                # For concat filter, we need to specify number of video (v) and audio (a) streams.
                # Example: [0:v][0:a][1:v][1:a]...concat=n=X:v=1:a=1[outv][outa]
                # ffmpeg-python's concat does this abstraction.

                # Probe files to see if they have video/audio to avoid errors with concat
                # This is a simplified check; ffprobe provides definitive info
                has_video_streams = False
                has_audio_streams = False
                
                streams_for_concat_v = []
                streams_for_concat_a = []

                for i_idx, i_stream in enumerate(ffmpeg_inputs):
                    # Simplistic: try to get video and audio. If one is missing, ffmpeg.concat might handle it
                    # or we might need to provide silent/blank streams.
                    # For robustness, the concat filter usually expects all segments to have the declared streams.
                    # Let's try to tell concat to use what's available.
                    # ffmpeg-python's `concat` tries to be smart.
                    
                    # Heuristic: if output is audio only, don't try to force video.
                    if not is_audio_only_output:
                        try:
                            # Check if stream has video. This is a bit of a hack with ffmpeg-python
                            # without running ffprobe first. We assume .video will exist or error.
                            probe = ffmpeg.probe(self.input_files[i_idx], cmd=FFPROBE_PATH)
                            if any(s['codec_type'] == 'video' for s in probe.get('streams', [])):
                                streams_for_concat_v.append(i_stream.video)
                                has_video_streams = True
                            else: # No video, add a dummy input for video concat if needed later
                                # This gets complex: creating blank video of correct duration
                                # For now, let's hope ffmpeg's concat filter handles missing video streams if v=1
                                pass # Will cause issue if other inputs have video and concat expects video from all
                        except ffmpeg.Error:
                            self.log_message(f"Warning: Could not access video for {os.path.basename(self.input_files[i_idx])}")
                            pass # Skip video part for this input

                    try:
                        probe = ffmpeg.probe(self.input_files[i_idx], cmd=FFPROBE_PATH)
                        if any(s['codec_type'] == 'audio' for s in probe.get('streams', [])):
                            streams_for_concat_a.append(i_stream.audio)
                            has_audio_streams = True
                        else: # No audio
                            pass
                    except ffmpeg.Error:
                        self.log_message(f"Warning: Could not access audio for {os.path.basename(self.input_files[i_idx])}")
                        pass # Skip audio part for this input                # Check if we should switch to audio-only output                # If there's no video stream, and the output format is video, we'll create a silent video
                if not has_video_streams and not is_audio_only_output:
                    self.log_message("No video streams found in inputs. Creating silent video with audio...")
                    
                    # Create a silent video stream of appropriate duration
                    first_probe = ffmpeg.probe(self.input_files[0], cmd=FFPROBE_PATH)
                    # Get the duration of audio files
                    total_duration = sum(float(probe['format']['duration']) 
                                      for probe in [ffmpeg.probe(f, cmd=FFPROBE_PATH) 
                                                  for f in self.input_files])
                      # Create a black video stream
                    black_video = (
                        ffmpeg
                        .input('color=c=black:s=1280x720:r=30', f='lavfi', t=total_duration)
                    )
                    streams_for_concat_v = [black_video.video]
                    has_video_streams = True
                
                if is_audio_only_output:
                    if not has_audio_streams or not streams_for_concat_a:
                        raise ValueError("No audio streams found in inputs for audio-only output.")
                    concatenated = ffmpeg.concat(*streams_for_concat_a, v=0, a=1).node
                    # output_params should not contain video-related parameters
                    video_params = ['vcodec', 'crf', 'preset', 'pix_fmt']
                    for param in video_params:
                        output_params.pop(param, None)
                    
                    # Set appropriate audio codec for the format
                    if output_format == 'mp3':
                        output_params['acodec'] = 'libmp3lame'
                        output_params['b:a'] = '192k'  # Good default for MP3
                    
                    process = (
                        ffmpeg
                        .output(concatenated[0], output_filepath, **output_params) # concatenated[0] is the audio output pad
                        .global_args(*ffmpeg_global_args)
                        .overwrite_output()
                    )
                else: # Video output (possibly with audio)
                    if not has_video_streams or not streams_for_concat_v:
                         raise ValueError("No video streams found in inputs for video output.")

                    final_streams_to_output = []
                    
                    # Concatenate video streams
                    concatenated_video = ffmpeg.concat(*streams_for_concat_v, v=1, a=0).node
                    final_streams_to_output.append(concatenated_video[0]) # Video output pad

                    if has_audio_streams and streams_for_concat_a:
                        # self.log_message(f"Audio streams for concat: {streams_for_concat_a}")
                        concatenated_audio = ffmpeg.concat(*streams_for_concat_a, v=0, a=1).node
                        final_streams_to_output.append(concatenated_audio[0]) # Audio output pad
                    else: # No audio streams or only some inputs had audio, or audio output not desired
                        self.log_message("No audio streams to concatenate or audio not requested in output.")
                        if 'acodec' in output_params and output_params['acodec'] != 'copy':
                            output_params.pop('acodec', None) 
                            output_params.pop('b:a', None)
                            output_params.pop('q:a', None)
                        # If acodec was 'copy' but no audio, ffmpeg might error or produce no audio track.
                        # It's better to remove audio output params if no audio is to be included.

                    process = (
                        ffmpeg
                        .output(*final_streams_to_output, output_filepath, **output_params)
                        .global_args(*ffmpeg_global_args)
                        .overwrite_output()
                    )

            # Log the command that will be run
            # Note: ffmpeg-python builds a complex command, sometimes with filter files.
            # The `process.compile()` gives the command list.
            cmd_list = process.compile(cmd=FFMPEG_PATH, overwrite_output=True)
            # For logging, join with shlex.quote for readability if paths have spaces
            # However, Popen needs a list of args, not a single string (unless shell=True, which is risky)
            self.log_message(f"Executing FFmpeg command: {' '.join(shlex.quote(str(c)) for c in cmd_list)}")            # Actually run the command
            # Using subprocess.Popen to capture stderr for logging
            # Use utf-8 encoding for handling Chinese characters in the output
            proc = subprocess.Popen(cmd_list, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, 
                                  encoding='utf-8', errors='replace', bufsize=1, 
                                  universal_newlines=True, startupinfo=get_startup_info())
            
            for line in proc.stdout:
                try:
                    self.log_message(line.strip())
                except UnicodeEncodeError:
                    # If we still get encoding errors, try to handle them gracefully
                    self.log_message(line.encode('utf-8', errors='replace').decode('utf-8'))
            
            proc.wait() # Wait for the process to complete

            if proc.returncode == 0:
                self.log_message(f"Successfully created: {output_filepath}")
                messagebox.showinfo("Success", f"Output file created: {output_filepath}")
            else:
                self.log_message(f"FFmpeg process failed with code {proc.returncode}.")
                # Stderr was already piped to log_message
                messagebox.showerror("FFmpeg Error", f"FFmpeg process failed. Check log for details.")

        except ffmpeg.Error as e:
            self.log_message(f"ffmpeg.Error: {e}")
            if e.stderr:
                 self.log_message(f"FFmpeg stderr: {e.stderr.decode('utf8')}")
            messagebox.showerror("Processing Error", f"An error occurred: {e}")
        except Exception as e:
            self.log_message(f"An unexpected error occurred: {e}")
            import traceback
            self.log_message(traceback.format_exc())
            messagebox.showerror("Error", f"An unexpected error occurred: {e}")
        finally:
            # Ensure GUI elements are re-enabled on the main thread
            self.root.after(0, self.finalize_merge_ui)

    def finalize_merge_ui(self):
        """Called from main thread to update UI after processing."""
        self.progressbar.stop()
        self.progressbar.config(mode='determinate')
        self.progress_var.set(0) # Reset progress
        self.merge_button.config(state=tk.NORMAL)
        self.log_message("Process finished.")


# --- Main Execution ---
if __name__ == "__main__":
    main_root = tk.Tk()
    app = AudioVideoMergerApp(main_root)
    main_root.mainloop()