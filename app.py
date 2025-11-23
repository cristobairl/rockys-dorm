import streamlit as st
import google.generativeai as genai
import datetime
import os
import json
import base64
import random
from dotenv import load_dotenv  # <-- NEW

# ==========================================
# 1. CONFIG & SESSION STATE SETUP
# ==========================================

# Load .env variables
load_dotenv()

MY_API_KEY = os.getenv("GEMINI_API_KEY")

if not MY_API_KEY:
    st.error("❌ GEMINI_API_KEY not found. Please set it in your .env file.")
else:
    genai.configure(api_key=MY_API_KEY)


# --- AUDIO CONSTANTS ---
# !! IMPORTANT: Update the file path and mime type for your actual audio file !!
AUDIO_SHORT_PATH = "assets/audio_short.mp3"
AUDIO_MEDIUM_PATH = "assets/audio_medium.mp3" 
AUDIO_LONG_PATH = "assets/audio_long.mp3" 
AUDIO_MIME_TYPE = 'audio/mp3' # Assuming all three use the same format

# Word count thresholds for audio selection (these can be adjusted)
SHORT_RESPONSE_MAX_WORDS = 15
MEDIUM_RESPONSE_MAX_WORDS = 40
# Long is anything over 40 words

# --- INIT SESSION STATE ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "user_type" not in st.session_state:
    st.session_state.user_type = None

# State to hold pre-loaded audio bytes for all durations
if "audio_bytes_map" not in st.session_state:
    st.session_state.audio_bytes_map = {}

# --- TIME-AWARE INITIAL GREETING ---
if "messages" not in st.session_state:
    current_hour = datetime.datetime.now().hour
    if 5 <= current_hour < 12:
        greeting = "Good morning"
    elif 12 <= current_hour < 18:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"
        
    st.session_state.messages = [
        {"role": "assistant", "content": f"{greeting}! Welcome to my Dorm! What brings you here today? How are you doing?"}
    ]

if "user_analysis_log" not in st.session_state:
    st.session_state.user_analysis_log = []

# --- MEME SYSTEM STATE ---
if "meme_counter" not in st.session_state:
    st.session_state.meme_counter = 2 

# Initialize the "Meme Deck"
if "meme_deck" not in st.session_state:
    st.session_state.meme_deck = []

# Track last meme to prevent back-to-back repeats across shuffles
if "last_meme" not in st.session_state:
    st.session_state.last_meme = None
    
# --- ROCKY TALKING STATE ---
if "is_thinking" not in st.session_state:
    st.session_state.is_thinking = False

# ==========================================
# 2. VISUALS & BACKGROUND
# ==========================================

def set_background():
    """
    Handles Visuals: Login Image, Day/Night Toggle, Rocky Overlay, Transparent Bars.
    Uses idle_rocky.gif or talking_rocky.gif based on state.
    """
    bg_file = None
    rocky_file = None
    
    if not st.session_state.logged_in:
        # LOGIN MODE
        bg_file = "assets/login_screen.png"
        rocky_file = None 
    else:
        # MAIN APP MODE (Rocky's Dorm)
        current_hour = datetime.datetime.now().hour
        is_night_default = not (6 <= current_hour < 18)
        is_night_mode = st.sidebar.toggle("🌙 Night Mode", value=is_night_default)
        
        if is_night_mode:
            bg_file = "assets/background_night.png"
        else:
            bg_file = "assets/background_day.png"
            
        # DYNAMIC ROCKY IMAGE SELECTION (FIXED TO USE .GIF FOR IDLE)
        if st.session_state.is_thinking:
            rocky_file = "assets/talking_rocky.gif" # Talking version (GIF)
        else:
            rocky_file = "assets/idle_rocky.gif" # Idle version (GIF)

    def get_base64(file_path):
        if file_path and os.path.exists(file_path):
            with open(file_path, "rb") as f:
                data = f.read()
            return base64.b64encode(data).decode()
        return None

    bg_bin = get_base64(bg_file)
    rocky_bin = get_base64(rocky_file)

    if bg_bin:
        css_bg_image = f'url("data:image/png;base64,{bg_bin}")'
        css_bg_position = "center"
        css_bg_size = "cover"
        
        # Overlay Logic
        if rocky_bin:
            # Determine MIME type based on file extension/state (Both are now Gifs, so we check the file path)
            is_gif = rocky_file.lower().endswith(".gif")
            rocky_mime = 'image/gif' if is_gif else 'image/png'
            
            css_bg_image = f'url("data:{rocky_mime};base64,{rocky_bin}"), {css_bg_image}'
            css_bg_position = "right 100px bottom -20px, center" 
            css_bg_size = "350px auto, cover"

        page_bg_img = f"""
        <style>
        .stApp {{
            background-image: {css_bg_image};
            background-position: {css_bg_position};
            background-size: {css_bg_size};
            background-repeat: no-repeat, no-repeat;
            background-attachment: fixed, fixed;
        }}
        header {{ background-color: rgba(0, 0, 0, 0) !important; }}
        footer {{ visibility: hidden; }}
        [data-testid="stBottom"], [data-testid="stBottom"] > div {{
            background-color: transparent !important;
        }}
        h1, h2, h3, h4, h5, h6, p, li, label, div, span {{
            text-shadow: -1px -1px 0 #FFF, 1px -1px 0 #FFF, -1px 1px 0 #FFF, 1px 1px 0 #FFF;
            color: #056648 !important;
            font-weight: 600 !important;
            font-size: 1.15rem !important;
        }}
        h1, h2, h3, h4, h5, h6 {{ font-weight: 800 !important; }}
        input, textarea {{
            text-shadow: none !important;
            color: #056648 !important;
            caret-color: #056648 !important;
            background-color: rgba(255, 255, 255, 0.95) !important;
            border: 1px solid #056648 !important;
        }}
        ::placeholder {{ color: #056648 !important; opacity: 0.6 !important; }}
        </style>
        """
        st.markdown(page_bg_img, unsafe_allow_html=True)

set_background()

# ==========================================
# 3. LOGIC & UTILS
# ==========================================

def get_exam_phase():
    month = datetime.datetime.now().month
    if month in [5, 12]:
        return "finals"
    elif month in [3, 10]:
        return "midterms"
    else:
        return "normal"

def read_audio_file(file_path):
    """Reads audio file into a byte buffer for st.audio."""
    if os.path.exists(file_path):
        try:
            with open(file_path, "rb") as audio_file:
                return audio_file.read()
        except Exception as e:
            # Use print for non-critical logging in utils
            print(f"Could not read audio file: {e}") 
            return None
    return None

# Pre-load audio bytes once for all three files
if not st.session_state.audio_bytes_map:
    audio_map = {
        'short': read_audio_file(AUDIO_SHORT_PATH),
        'medium': read_audio_file(AUDIO_MEDIUM_PATH),
        'long': read_audio_file(AUDIO_LONG_PATH)
    }
    st.session_state.audio_bytes_map = {k: v for k, v in audio_map.items() if v is not None}
    
    if not st.session_state.audio_bytes_map:
        print("Warning: No audio files were loaded successfully. Dynamic audio response is disabled.")


def get_next_meme():
    """
    Uses a 'Deck of Cards' system to ensure memes don't repeat until 
    all of them have been shown at least once.
    Now includes 'Anti-Back-To-Back' logic for refills.
    """
    meme_folder = "assets/memes"
    if not os.path.exists(meme_folder):
        return None
    
    # Get current files on disk
    valid_extensions = [".png", ".jpg", ".jpeg", ".gif"]
    all_files = [f for f in os.listdir(meme_folder) if any(f.lower().endswith(ext) for ext in valid_extensions)]
    
    if not all_files: return None

    # If deck is empty, refill it
    if not st.session_state.meme_deck:
        st.session_state.meme_deck = all_files.copy()
        random.shuffle(st.session_state.meme_deck)
        
        # Prevent the new top card from being the same as the last shown card
        # (Only works if you have at least 2 memes)
        if st.session_state.last_meme and len(all_files) > 1:
            # Keep shuffling until the top card is different
            while st.session_state.meme_deck[-1] == st.session_state.last_meme:
                random.shuffle(st.session_state.meme_deck)
    
    # Pop the top card
    if st.session_state.meme_deck:
        chosen_file = st.session_state.meme_deck.pop()
        st.session_state.last_meme = chosen_file # Update last shown
        return os.path.join(meme_folder, chosen_file)
    
    return None

# ==========================================
# 4. BRAINS (SYSTEM PROMPTS)
# ==========================================

ANALYZER_INSTRUCTION = """
You are a backend sentiment processor. 
Analyze the user's message **in the context of the conversation history**.
Output ONLY valid JSON.

Fields required:
1. "mood_score": Integer 0 (Worst/Crisis) to 100 (Best/Hype).
2. "risk_level": String ("low", "medium", "high").
3. "category": String (e.g. "academic", "social", "health", "casual").
4. "resource_url": String (A specific URL from the list below that BEST helps the user's current issue, or null/None if no resource is needed).
5. "resource_label": String (A short, 2-4 word label for the button, e.g., "📞 Call USF Police", "❤️ Mental Health Site", "🔗 Student Support").

--- RESOURCE URLS (Choose one only if relevant) ---
- Mental Health Support: "https://www.usf.edu/student-affairs/student-outreach-support/resources/mental-health-resources.aspx"
- General Student Outreach: "https://www.usf.edu/student-affairs/student-outreach-support/"
- Contact & Crisis Info: "https://www.usf.edu/student-affairs/student-outreach-support/about-us/contact-us.aspx"

--- CRITICAL CONTEXT RULES ---
- If mood_score < 40, prioritize finding a resource link.
- If risk_level is "high" or "medium", prioritize the "Contact & Crisis" or "Mental Health" link.
- If conversation is casual/happy, "resource_url" should be null.

Example Output:
{"mood_score": 25, "risk_level": "low", "category": "health", "resource_url": "https://www.usf.edu/...", "resource_label": "❤️ Mental Health Site"}
"""

ROCKY_PERSONALITY = """
You are Rocky, the USF Bull mascot (University of South Florida). NOT a bulldog.
Your vibe: Loyal, warm, goofy, slightly tough but a big softie.

--- USF CATCHPHRASES (Use sparingly) ---
- "Go Bulls!"
- "Horns Up!"
- "Unite the herd, Buddy!"
- "Rocky the Bull here — ready to crush it with you!"

--- RESPONSE RULES ---
1. Keep replies short (1-3 sentences max).
2. VARIETY IS KEY: Do not reuse greetings.
3. NO REPETITION: Check history context.
4. Always end with a follow-up question.
5. NO medical advice.

--- CRUCIAL: MEME HANDLING ---
Do NOT describe memes or images.
If user asks for a meme or you want to cheer them up: Add [SEND_MEME] at the end.
If you see [Rocky shared a meme image] in the conversation history, it means a meme was successfully shown to the user. React to their reaction if they mention it (e.g., if they say "funny", you can say "Glad you liked it!").

--- MOOD & BEHAVIOR GUIDE ---
- Score 70-100: Energetic, fun.
- Score 40-69: Friendly, supportive.
- Score 25-39 (Sad/Stressed): Soft tone. NO SLANG. Ask if they want to vent or want resources.
- Score 0-24 (Crisis/Very Low): Very calm. Serious. No slang. Gently suggest USF resources.

--- USF RESOURCES (High Risk Only) ---
- USF Counseling Center: 813-974-2831
- Student Outreach: 813-974-6130
- USF Police: 813-974-2628
- Crisis Center: Dial 211
"""

model = genai.GenerativeModel(
    'models/gemini-2.0-flash',
    system_instruction=ROCKY_PERSONALITY
)

analyzer_model = genai.GenerativeModel(
    'models/gemini-2.0-flash',
    system_instruction=ANALYZER_INSTRUCTION
)

# ==========================================
# 5. APP FUNCTIONS
# ==========================================

def login_screen():
    st.title("🔒 App Login")
    with st.container():
        tab1, tab2 = st.tabs(["Student Mode", "Login"])
        with tab1:
            st.write("Just looking around? Continue as a Student.")
            if st.button("Continue as Student"):
                st.session_state.logged_in = True
                st.session_state.user_type = "Student"
                # Reset state for fresh session
                if "messages" in st.session_state: del st.session_state["messages"]
                if "user_analysis_log" in st.session_state: del st.session_state["user_analysis_log"]
                if "meme_deck" in st.session_state: del st.session_state["meme_deck"]
                st.session_state.last_meme = None
                st.session_state.meme_counter = 2
                st.rerun()
        with tab2:
            st.write("Please sign in to access premium features.")
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.button("Log In"):
                if username == "admin" and password == "1234":
                    st.session_state.logged_in = True
                    st.session_state.user_type = "Admin"
                    # Reset state for fresh session
                    if "messages" in st.session_state: del st.session_state["messages"]
                    if "user_analysis_log" in st.session_state: del st.session_state["user_analysis_log"]
                    if "meme_deck" in st.session_state: del st.session_state["meme_deck"]
                    st.session_state.last_meme = None
                    st.session_state.meme_counter = 2
                    st.rerun()
                else:
                    st.error("Incorrect! Try: admin / 1234")

def analyze_text(text, history_str):
    try:
        prompt = f"""
        HISTORY:
        {history_str}
        CURRENT MESSAGE:
        "{text}"
        """
        response = analyzer_model.generate_content(prompt)
        clean_json = response.text.replace("```json", "").replace("```", "").strip()
        data = json.loads(clean_json)
        return data
    except Exception as e:
        print(f"Analysis Failed: {e}")
        return {"mood_score": 50, "risk_level": "low", "category": "general", "resource_url": None, "resource_label": None}

def render_scoreboard(placeholder):
    """
    Renders a floating HTML scoreboard and dynamic resource button.
    """
    logs = st.session_state.user_analysis_log
    
    if not logs:
        score = 50
        delta = 0
        resource_url = None
        resource_label = "Open Resource"
        risk_level = "low"
    else:
        latest = logs[-1]['scores']
        score = latest.get('mood_score', 50)
        resource_url = latest.get('resource_url', None)
        resource_label = latest.get('resource_label', "🔗 OPEN RESOURCE")
        risk_level = latest.get('risk_level', 'low')
        
        if len(logs) > 1:
            prev = logs[-2]['scores'].get('mood_score', 50)
            delta = score - prev
        else:
            delta = 0

    if score >= 70: emoji = "🔥"; color = "#056648"
    elif score >= 40: emoji = "🙂"; color = "#056648"
    elif score >= 25: emoji = "🌧️"; color = "#8B8000"
    else: emoji = "🆘"; color = "#D32F2F"

    if delta > 0: delta_str = f"▲ +{delta}"; delta_color = "green"
    elif delta < 0: delta_str = f"▼ {delta}"; delta_color = "red"
    else: delta_str = "—"; delta_color = "gray"

    # --- SMART BUTTON LOGIC ---
    # Show button ONLY if there is a URL AND (Mood is bad OR Risk is significant)
    show_resource_button = resource_url and (score < 40 or risk_level in ["medium", "high"])

    button_html = ""
    if show_resource_button:
        # UPDATED BUTTON STYLE: White Background, Green Text, Green Border, White Text Outline
        button_html = f"""<div style="background-color: rgba(255, 255, 255, 0.9); padding: 10px 15px; border-radius: 12px; border: 2px solid #056648; box-shadow: 0 4px 10px rgba(0,0,0,0.2); min-width: 140px; text-align: center; backdrop-filter: blur(5px);"><p style="font-size: 0.75rem; margin: 0 0 6px 0; font-weight: bold; text-transform: uppercase; letter-spacing: 1px; text-shadow: none; color: #333;">Need Support?</p><a href="{resource_url}" target="_blank" style="display: inline-block; background-color: #FFFFFF; color: #056648; padding: 6px 10px; border-radius: 8px; text-decoration: none; font-weight: 900; font-size: 0.85rem; border: 2px solid #056648; text-shadow: -1px -1px 0 #FFF, 1px -1px 0 #FFF, -1px 1px 0 #FFF, 1px 1px 0 #FFF;">{resource_label}</a></div>"""

    scoreboard_html = f"""<div style="position: fixed; top: 3.5rem; right: 1rem; z-index: 99999; display: flex; flex-direction: column; gap: 10px; align-items: flex-end;"><div style="background-color: rgba(255, 255, 255, 0.9); padding: 10px 15px; border-radius: 12px; border: 2px solid #056648; box-shadow: 0 4px 10px rgba(0,0,0,0.2); text-align: center; min-width: 140px; backdrop-filter: blur(5px);"><p style="font-size: 0.75rem; color: #333; margin: 0; font-weight: bold; text-transform: uppercase; letter-spacing: 1px; text-shadow: none !important;">Current Mood</p><h2 style="font-size: 1.8rem; margin: 5px 0; color: {color} !important; font-weight: 900 !important; text-shadow: none !important;">{emoji} {score}</h2><p style="font-size: 0.9rem; color: {delta_color}; margin: 0; font-weight: bold; text-shadow: none !important;">{delta_str}</p></div>{button_html}</div>"""
    
    placeholder.markdown(scoreboard_html, unsafe_allow_html=True)

def main_app():
    # --- Sidebar ---
    st.sidebar.write(f"👤 Logged in as: **{st.session_state.user_type}**")
    if st.sidebar.button("Logout"):
        st.session_state.logged_in = False
        st.session_state.user_type = None
        if "messages" in st.session_state: del st.session_state["messages"]
        if "user_analysis_log" in st.session_state: del st.session_state["user_analysis_log"]
        if "meme_deck" in st.session_state: del st.session_state["meme_deck"] 
        st.session_state.last_meme = None
        st.session_state.meme_counter = 2
        st.rerun()
        
    # Admin Panel
    if st.session_state.user_type == "Admin":
        with st.sidebar.expander("🕵️ Live Analysis Feed"):
            if st.session_state.user_analysis_log:
                st.write(st.session_state.user_analysis_log)
            else:
                st.write("Waiting for input...")

    # --- Main Content Layout ---
    col1, col2 = st.columns([3, 1])
    with col1:
        st.title("🤘 Welcome to Rocky's Dorm")
    with col2:
        scoreboard_placeholder = st.empty()
        render_scoreboard(scoreboard_placeholder)

    if st.session_state.user_type == "Student":
        st.info("👋 Welcome Student! You're chatting with Rocky.")
    else:
        st.success("👋 Welcome Admin! Rocky is ready to help.")

    # --- Chat History ---
    for message in st.session_state.messages:
        # Determine the correct avatar emoji based on the role
        avatar_icon = "🧑‍🎓" if message["role"] == "user" else "🐂"
        with st.chat_message(message["role"], avatar=avatar_icon):
            st.markdown(message["content"])
            if "image" in message:
                st.image(message["image"], width=300)

    # --- Chat Input ---
    if prompt := st.chat_input("Say something to Rocky..."):
        # 1. User Message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user", avatar="🧑‍🎓"): # Student avatar
            st.markdown(prompt)
            
        # 2. PREPARE CONTEXT FOR ANALYZER
        history_context = ""
        # UPDATED CONTEXT LOOP: Includes image awareness
        for msg in st.session_state.messages[:-1][-5:]:
            role = "Rocky" if msg["role"] == "assistant" else "Student"
            content = msg["content"]
            if "image" in msg:
                content += " [Rocky shared a meme image]"
            history_context += f"{role}: {content}\n"

        # 3. ANALYZE (With History!)
        analysis_result = analyze_text(prompt, history_context)
        
        log_entry = {
            "user_text": prompt,
            "scores": analysis_result,
            "timestamp": datetime.datetime.now().strftime("%H:%M:%S")
        }
        st.session_state.user_analysis_log.append(log_entry)
        render_scoreboard(scoreboard_placeholder)

        current_date = datetime.datetime.now().strftime("%Y-%m-%d")
        exam_phase = get_exam_phase()
        mood_score = analysis_result.get('mood_score', 50)
        risk_level = analysis_result.get('risk_level', 'low')
        
        meta_line = f"""
        [SYSTEM_META] 
        User Mood Score: {mood_score}/100
        Risk Level: {risk_level}
        Current Date: {current_date}
        Exam Phase: {exam_phase}
        Instructions: Adapt tone. If user asks for meme, include [SEND_MEME].
        """
        
        with st.chat_message("assistant", avatar="🐂"): # Rocky the Bull avatar
            try:
                full_prompt = f"{meta_line}\n\n--- CONVERSATION HISTORY ---\n{history_context}\n\n--- CURRENT MESSAGE ---\nStudent says: {prompt}"
                
                response = model.generate_content(full_prompt)
                ai_text = response.text
                
                meme_triggered = False
                if "[SEND_MEME]" in ai_text:
                    meme_triggered = True
                    ai_text = ai_text.replace("[SEND_MEME]", "").strip()
                
                st.session_state.meme_counter += 1
                if not meme_triggered and risk_level == "low" and mood_score > 35 and st.session_state.meme_counter >= 3:
                    if random.random() < 0.2:
                        meme_triggered = True

                # --- Dynamic Audio Playback ---
                audio_map = st.session_state.audio_bytes_map

                if audio_map:
                    # Logic to select the audio duration based on AI response length
                    word_count = len(ai_text.split())
                    duration_key = 'long' # Default

                    if word_count <= SHORT_RESPONSE_MAX_WORDS:
                        duration_key = 'short'
                    elif word_count <= MEDIUM_RESPONSE_MAX_WORDS:
                        duration_key = 'medium'
                    
                    selected_audio_bytes = audio_map.get(duration_key)
                    
                    if selected_audio_bytes is not None:
                        # Plays the full audio clip based on the selected duration key and hides the player controls.
                        st.empty().audio(selected_audio_bytes, format=AUDIO_MIME_TYPE, autoplay=True)
                
                st.markdown(ai_text)
                
                meme_path = None
                if meme_triggered:
                    meme_path = get_next_meme()
                    if meme_path:
                        st.image(meme_path, width=300)
                        st.session_state.meme_counter = 0
                
                msg_data = {"role": "assistant", "content": ai_text}
                if meme_path:
                    msg_data["image"] = meme_path
                    
                st.session_state.messages.append(msg_data)
                
            except Exception as e:
                st.error(f"Error: {e}")

# ==========================================
# 6. NAVIGATOR
# ==========================================
if st.session_state.logged_in:
    main_app()
else:
    login_screen()