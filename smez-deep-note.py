import numpy as np
from scipy.io.wavfile import write
from scipy.interpolate import interp1d 
from scipy import signal 
import os
import random 
import argparse 

# --- Configuration ---
NUM_WAVES = 30
BASE_FREQ_MIN = 200.0
BASE_FREQ_MAX = 400.0
BASE_DETUNE_MIN = 10.0
BASE_DETUNE_MAX = 20.0
SAMPLE_RATE = 192000 # Hz
# OUTPUT_FILENAME will be generated dynamically in main()

# --- Phase Durations ---
WOBBLE_DURATION = 12.0 
SPREAD_DURATION = 4.0  
ASCEND_DURATION = 4.0  
SUSTAIN_DURATION = 16.0 

DURATION_SECONDS = WOBBLE_DURATION + SPREAD_DURATION + ASCEND_DURATION + SUSTAIN_DURATION

# --- Movement Configuration ---
MOVEMENT_RANGE_MIN = 10.0 
MOVEMENT_RANGE_MAX = 20.0 
SEGMENT_DURATION_MIN = 0.5 
SEGMENT_DURATION_MAX = 2.0 

# --- Glide/Spread Configuration ---
BASS_GLIDE_AMOUNT = -100.0 
TREBLE_GLIDE_AMOUNT = 100.0 
BASS_WAVE_COUNT = 10 

# --- Filter Configuration (Defaults) ---
DEFAULT_LP1 = 2500.0
DEFAULT_LP_SWEEP_START = 2500.0
DEFAULT_LP_SWEEP_END = 7000.0
FILTER_ORDER = 4
FILTER_CHUNK_SIZE = 512

# --- Final Processing Configuration (Defaults) ---
DEFAULT_FINAL_DETUNE_MAX = 4.0
DEFAULT_FADE_IN_SECONDS = 9.0
DEFAULT_FADE_OUT_SECONDS = 6.0
DEFAULT_SIDE_FADE_IN_SECONDS = 10.0
DEFAULT_N_GENERATIONS = 1 # New default

EQ_CENTER_HZ = 100.0 
EQ_GAIN_DB = 10.0 
EQ_Q = 0.6 

# --- Target Frequencies (D5 Power Chord) ---
target_base_freqs = (
    [36.71] * 2 + # Zero detune
    [73.42] * 2 + # Zero detune
    [110.00] * 2 + # Zero detune
    [146.83] * 3 + 
    [220.00] * 3 + 
    [293.66] * 3 + 
    [440.00] * 3 + 
    [587.33] * 3 + 
    [880.00] * 3 + 
    [1174.66] * 3 +
    [1760.00] * 3  # A6
)

#################################################################
# --- FUNCTION TO GENERATE ONE MONO CHANNEL ---
#################################################################
def generate_mono_track(channel_name, lp1, lp_sweep_start, lp_sweep_end, final_detune_max, fade_in_s, fade_out_s, side_fade_in_s, generation_id=0):
    
    # Assign filter values from arguments
    CUTOFF_PHASE1 = lp1
    CUTOFF_PHASE2_START = lp_sweep_start
    CUTOFF_PHASE2_END = lp_sweep_end
    CUTOFF_PHASE3 = lp_sweep_end
    
    # Assign detune
    FINAL_DETUNE_MIN = 0.0
    FINAL_DETUNE_MAX = final_detune_max
    
    # Assign fade times
    FADE_IN_SECONDS = fade_in_s
    FADE_OUT_SECONDS = fade_out_s

    if generation_id == 0:
        print(f"[{channel_name}] Generating with LP1={CUTOFF_PHASE1}Hz, Sweep={CUTOFF_PHASE2_START}-{CUTOFF_PHASE2_END}Hz")
    else:
        print(f"[{channel_name}] Generating iteration {generation_id + 1}...")

    # 1. Setup Time Array and Segment Time Points
    num_samples = int(SAMPLE_RATE * DURATION_SECONDS)
    t = np.linspace(0.0, DURATION_SECONDS, num_samples, endpoint=False)

    # Define phase boundary times
    spread_start_time = WOBBLE_DURATION 
    ascend_start_time = WOBBLE_DURATION + SPREAD_DURATION 
    sustain_start_time = WOBBLE_DURATION + SPREAD_DURATION + ASCEND_DURATION 

    # Get sample indices for phase transitions
    ascend_start_sample = int(SAMPLE_RATE * ascend_start_time)
    sustain_start_sample = int(SAMPLE_RATE * sustain_start_time)

    # Build segment points for the WOBBLE phase (0s to 12s)
    segment_time_points = [0.0]
    current_time = 0.0
    while current_time < WOBBLE_DURATION:
        segment_length = random.uniform(SEGMENT_DURATION_MIN, SEGMENT_DURATION_MAX)
        current_time += segment_length
        if current_time >= WOBBLE_DURATION:
            break
        segment_time_points.append(current_time)

    # Add the hard boundaries
    segment_time_points.append(spread_start_time)
    segment_time_points.append(ascend_start_time)
    segment_time_points.append(sustain_start_time)
    segment_time_points.append(DURATION_SECONDS)

    segment_time_points = np.unique(segment_time_points)
    num_segments = len(segment_time_points)

    # 2. Determine Base Frequencies (Initial Detune)
    base_frequencies = np.linspace(BASE_FREQ_MIN, BASE_FREQ_MAX, NUM_WAVES)
    initial_detune = np.random.uniform(-BASE_DETUNE_MAX, BASE_DETUNE_MAX, NUM_WAVES)
    initial_frequencies = base_frequencies + initial_detune

    # 3. Create Frequency Trajectories (Control Points)
    freq_trajectory = np.zeros((NUM_WAVES, num_segments))
    freq_trajectory[:, 0] = initial_frequencies

    # Phase 1: Wobble (0s to 12s)
    wobble_indices = np.where(segment_time_points <= WOBBLE_DURATION)[0][1:] 
    for i in range(NUM_WAVES):
        current_freq = initial_frequencies[i]
        for j in wobble_indices:
            wobble_magnitude = np.random.uniform(MOVEMENT_RANGE_MIN, MOVEMENT_RANGE_MAX)
            wobble_sign = np.random.choice([-1.0, 1.0])
            current_freq += wobble_magnitude * wobble_sign
            current_freq = np.clip(current_freq, BASE_FREQ_MIN * 0.9, BASE_FREQ_MAX * 1.1)
            freq_trajectory[i, j] = current_freq

    # Phase 2: Spread (12s to 16s)
    spread_start_index = np.where(segment_time_points == spread_start_time)[0][0]
    spread_end_index = np.where(segment_time_points == ascend_start_time)[0][0]
    
    for i in range(NUM_WAVES):
        f_start_spread = freq_trajectory[i, spread_start_index]
        if i < BASS_WAVE_COUNT:
            f_end_spread = f_start_spread + BASS_GLIDE_AMOUNT
            f_end_spread = max(20.0, f_end_spread) 
        else:
            f_end_spread = f_start_spread + TREBLE_GLIDE_AMOUNT
            f_end_spread = min(2000.0, f_end_spread) 
        freq_trajectory[i, spread_end_index] = f_end_spread

    # Phase 3 & 4: Ascend (16s-20s) and Sustain (20s-36s)
    ascend_end_index = np.where(segment_time_points == sustain_start_time)[0][0]
    sustain_end_index = np.where(segment_time_points == DURATION_SECONDS)[0][0]
    for i in range(NUM_WAVES):
        f_target = target_base_freqs[i]
        
        # Determine the effective detune range for this wave
        effective_detune_max = FINAL_DETUNE_MAX
        
        # --- LOGIC: Zero detune for the 6 lowest bass waves (indices 0 to 5) ---
        if i < 6:
            effective_detune_max = 0.0 # Force zero detune for perfect stability
            
        # Calculate final static detune (0-N Hz)
        detune_mag = np.random.uniform(FINAL_DETUNE_MIN, effective_detune_max)
        detune_sign = np.random.choice([-1.0, 1.0])
        f_final_detuned = f_target + (detune_mag * detune_sign)
        
        freq_trajectory[i, ascend_end_index] = f_final_detuned
        freq_trajectory[i, sustain_end_index] = f_final_detuned

    # 4. Generate and Combine Waves (UNFILTERED)
    combined_wave = np.zeros(num_samples, dtype=np.float32)
    for i in range(NUM_WAVES):
        frequency_profile = np.zeros(num_samples)

        # Phase 1 (0-16s): Linear Wobble/Spread
        indices_phase1 = np.where(segment_time_points <= ascend_start_time)[0]
        time_points_phase1 = segment_time_points[indices_phase1]
        freq_points_phase1 = freq_trajectory[i, indices_phase1]
        interp_func_linear = interp1d(time_points_phase1, freq_points_phase1, kind='linear')
        time_vector_phase1 = t[:ascend_start_sample]
        if len(time_vector_phase1) > 0:
            frequency_profile[:ascend_start_sample] = interp_func_linear(time_vector_phase1)

        # Phase 2 (16-20s): Linear Ascend
        f_start_ascend = freq_trajectory[i, spread_end_index] 
        f_end_ascend = freq_trajectory[i, ascend_end_index]   
        num_samples_phase2 = sustain_start_sample - ascend_start_sample
        frequency_profile[ascend_start_sample:sustain_start_sample] = np.linspace(
            f_start_ascend, f_end_ascend, num_samples_phase2
        )

        # Phase 3 (20-36s): Flat Sustain
        f_sustain_center = freq_trajectory[i, ascend_end_index] 
        frequency_profile[sustain_start_sample:] = f_sustain_center
        
        delta_t = 1.0 / SAMPLE_RATE
        frequency_profile = np.clip(frequency_profile, 0.01, None) 
        phase = 2.0 * np.pi * frequency_profile * delta_t
        instantaneous_phase = np.cumsum(phase)
        wave = signal.sawtooth(instantaneous_phase, width=1.0) 
        combined_wave += wave

    # 5. Apply Time-Varying Low-Pass Filter
    filtered_wave = np.zeros_like(combined_wave)

    # Filter Phase 1 (0-16s)
    sos1 = signal.butter(FILTER_ORDER, CUTOFF_PHASE1, btype='low', fs=SAMPLE_RATE, output='sos')
    zi = signal.sosfilt_zi(sos1)
    filtered_wave[:ascend_start_sample], zi = signal.sosfilt(sos1, combined_wave[:ascend_start_sample], zi=zi)

    # Filter Phase 2 (16-20s): Logarithmic Sweep
    current_sample = ascend_start_sample
    num_samples_sweep = sustain_start_sample - current_sample
    is_log_sweep = (CUTOFF_PHASE2_START > 0 and CUTOFF_PHASE2_END > 0)

    while current_sample < sustain_start_sample:
        chunk_end = min(current_sample + FILTER_CHUNK_SIZE, sustain_start_sample)
        sweep_fraction = (current_sample - ascend_start_sample) / num_samples_sweep
        
        if is_log_sweep:
            current_cutoff = CUTOFF_PHASE2_START * ((CUTOFF_PHASE2_END / CUTOFF_PHASE2_START) ** sweep_fraction)
        else:
            current_cutoff = CUTOFF_PHASE2_START + (sweep_fraction * (CUTOFF_PHASE2_END - CUTOFF_PHASE2_START))
        
        current_cutoff = np.clip(current_cutoff, 10.0, SAMPLE_RATE / 2.0 - 1)

        sos_sweep = signal.butter(FILTER_ORDER, current_cutoff, btype='low', fs=SAMPLE_RATE, output='sos')
        chunk_data = combined_wave[current_sample:chunk_end]
        filtered_wave[current_sample:chunk_end], zi = signal.sosfilt(sos_sweep, chunk_data, zi=zi)
        current_sample = chunk_end

    # Filter Phase 3 (20-36s)
    cutoff3_safe = np.clip(CUTOFF_PHASE3, 10.0, SAMPLE_RATE / 2.0 - 1)
    sos3 = signal.butter(FILTER_ORDER, cutoff3_safe, btype='low', fs=SAMPLE_RATE, output='sos')
    filtered_wave[sustain_start_sample:], zi = signal.sosfilt(sos3, combined_wave[sustain_start_sample:], zi=zi)

    # 6. Apply Amplitude Envelope (Fade In/Out)
    fade_in_samples = int(FADE_IN_SECONDS * SAMPLE_RATE)
    fade_out_samples = int(FADE_OUT_SECONDS * SAMPLE_RATE)
    sustain_samples = num_samples - fade_in_samples - fade_out_samples

    if sustain_samples < 0:
        fade_in_samples = min(fade_in_samples, num_samples // 2)
        fade_out_samples = min(fade_out_samples, num_samples - fade_in_samples)
        sustain_samples = num_samples - fade_in_samples - fade_out_samples

    fade_in = np.linspace(0.0, 1.0, fade_in_samples)
    sustain = np.ones(sustain_samples)
    fade_out = np.linspace(1.0, 0.0, fade_out_samples)

    envelope = np.concatenate((fade_in, sustain, fade_out))
    enveloped_wave = filtered_wave * envelope

    # 7. Apply EQ Boost (10dB @ 100Hz, Q=0.6)
    A = 10**(EQ_GAIN_DB / 40.0)
    w0 = 2.0 * np.pi * EQ_CENTER_HZ / SAMPLE_RATE
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)
    alpha = sin_w0 / (2.0 * EQ_Q)

    b0 = 1.0 + alpha * A
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / A

    b = [b0/a0, b1/a0, b2/a0]
    a = [1.0, a1/a0, a2/a0]

    eq_wave = signal.lfilter(b, a, enveloped_wave)
    
    return eq_wave

#################################################################
# --- FUNCTION TO GENERATE AND PROCESS STEREO TRACK (1 ITERATION) ---
#################################################################
def generate_and_process_stereo_track(args, iteration_id):
    
    # 1. Generate Left and Right channels independently
    left_channel_float = generate_mono_track("Left", args.lp1, args.lp_sweep_start, args.lp_sweep_end, 
                                            args.final_detune_max, args.fade_in_s, args.fade_out_s, args.side_fade_in_s, iteration_id)
    right_channel_float = generate_mono_track("Right", args.lp1, args.lp_sweep_start, args.lp_sweep_end, 
                                             args.final_detune_max, args.fade_in_s, args.fade_out_s, args.side_fade_in_s, iteration_id)

    # 2. Mid/Side Processing
    mid_channel = (left_channel_float + right_channel_float) / 2.0
    side_channel = (left_channel_float - right_channel_float) / 2.0

    num_samples = len(mid_channel)
    side_fade_samples = int(args.side_fade_in_s * SAMPLE_RATE)
    side_sustain_samples = num_samples - side_fade_samples

    if side_sustain_samples < 0:
        side_fade_samples = num_samples
        side_sustain_samples = 0

    # Logarithmic fade for side channel widening
    log_fade_in = np.logspace(np.log10(0.001), np.log10(1.0), side_fade_samples)
    side_sustain = np.ones(side_sustain_samples)
    side_envelope = np.concatenate((log_fade_in, side_sustain))

    side_channel_processed = side_channel * side_envelope

    left_channel_final = mid_channel + side_channel_processed
    right_channel_final = mid_channel - side_channel_processed

    # 3. Combine into a stereo array
    return np.stack([left_channel_final, right_channel_final], axis=1)


#################################################################
# --- MAIN EXECUTION ---
#################################################################

# 1. Argument Parsing
parser = argparse.ArgumentParser(
    description="Generate a complex stereo sawtooth sound with full parametric control.",
    formatter_class=argparse.ArgumentDefaultsHelpFormatter
)
parser.add_argument('--lp1', type=float, default=DEFAULT_LP1, 
                    help='Lowpass cutoff (Hz) for Phase 1 (0-16s).')
parser.add_argument('--lp_sweep_start', type=float, default=DEFAULT_LP_SWEEP_START, 
                    help='Lowpass sweep start (Hz) for Phase 2 (16-20s).')
parser.add_argument('--lp_sweep_end', type=float, default=DEFAULT_LP_SWEEP_END, 
                    help='Lowpass sweep end (Hz) for Phase 2 (16-20s) and cutoff for Phase 3.')
parser.add_argument('--final_detune_max', type=float, default=DEFAULT_FINAL_DETUNE_MAX, 
                    help='Maximum random detune (0 to N Hz) applied to the final chord.')
parser.add_argument('--fade_in_s', type=float, default=DEFAULT_FADE_IN_SECONDS, 
                    help='Total fade-in duration (seconds) for the whole track.')
parser.add_argument('--fade_out_s', type=float, default=DEFAULT_FADE_OUT_SECONDS, 
                    help='Total fade-out duration (seconds) for the whole track.')
parser.add_argument('--side_fade_in_s', type=float, default=DEFAULT_SIDE_FADE_IN_SECONDS, 
                    help='Logarithmic fade-in duration (seconds) for the Side channel (stereo widening).')
parser.add_argument('--n_generations', type=int, default=DEFAULT_N_GENERATIONS, 
                    help='Number of sound generations to mix for a thicker result (N=1 is normal).')

args = parser.parse_args()

# 2. Dynamic Filename Creation
q_str_safe = str(EQ_Q).replace('.', '')

filename_parts = [
    f"lp{int(args.lp1)}",
    f"sweep{int(args.lp_sweep_start)}to{int(args.lp_sweep_end)}",
    f"detune{int(args.final_detune_max)}",
    f"sidefade{int(args.side_fade_in_s)}s",
    f"fadein{int(args.fade_in_s)}s",
    f"fadeout{int(args.fade_out_s)}s",
    f"EQ{int(EQ_CENTER_HZ)}hz{int(EQ_GAIN_DB)}dbq{q_str_safe}"
]

if args.n_generations > 1:
    filename_parts.append(f"MIX{args.n_generations}x")

OUTPUT_FILENAME = "THX_" + "_".join(filename_parts) + ".wav"


print("\n--- Audio Generation Settings ---")
print(f"Number of Generations (N): {args.n_generations}")
print(f"Final Detune Range (High Notes): 0 - {args.final_detune_max} Hz")
print(f"Final Detune Range (Bass Notes): 0 - 0.00 Hz (Perfectly Stable)")
print(f"Overall Fade In/Out: {args.fade_in_s}s / {args.fade_out_s}s")
print(f"Side Channel Fade-In: {args.side_fade_in_s}s (Logarithmic)")
print(f"EQ Boost: +{EQ_GAIN_DB}dB at {EQ_CENTER_HZ} Hz (Q={EQ_Q})")
print("---------------------------------\n")

# 3. Loop and Mix Generations
num_samples = int(SAMPLE_RATE * DURATION_SECONDS)
final_stereo_mix = np.zeros((num_samples, 2), dtype=np.float32)

if args.n_generations > 1:
    print(f"Starting {args.n_generations} sound generations and mixing...")
    
for i in range(args.n_generations):
    stereo_track_i = generate_and_process_stereo_track(args, i)
    final_stereo_mix += stereo_track_i
    
# 4. Normalize TOGETHER
print("\nNormalizing total stereo mix...")
max_amplitude = np.max(np.abs(final_stereo_mix))
if max_amplitude > 0:
    # Use a slightly lower max amplitude (0.95) to prevent clipping after 16-bit conversion
    normalized_stereo_float = final_stereo_mix * (0.95 / max_amplitude)
else:
    normalized_stereo_float = final_stereo_mix

# 5. Convert to 16-bit
audio_data = (normalized_stereo_float * 32767).astype(np.int16)

# 6. Export to WAV file
write(OUTPUT_FILENAME, SAMPLE_RATE, audio_data)

print(f"\nSuccessfully exported STEREO file to **{OUTPUT_FILENAME}**")