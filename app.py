
import streamlit as st
import cv2
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image
from io import BytesIO
from streamlit_cropper import st_cropper
from streamlit_webrtc import webrtc_streamer, VideoProcessorBase
import av
import zipfile
import threading
import hashlib

st.set_page_config(
    page_title="Fotoğraf Düzenleme Stüdyosu",
    page_icon="📸",
    layout="wide"
)

st.title("📸 Fotoğraf Düzenleme Stüdyosu")
st.caption("Fotoğraflarını düzenle, filtrele ve analiz et.")


# ==================================================
# GÖRÜNTÜ İŞLEME FONKSİYONLARI
# ==================================================

def apply_brightness_contrast(image, brightness, contrast):
    result = image.astype(np.float32) * contrast + brightness
    return np.clip(result, 0, 255).astype(np.uint8)


def apply_gamma(image, gamma_value):
    table = np.array([
        ((i / 255.0) ** (1.0 / gamma_value)) * 255
        for i in range(256)
    ]).astype("uint8")
    return cv2.LUT(image, table)


def apply_enhancement(image, method, strength, clip_limit):
    if method == "Yok":
        return image.copy()

    lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)

    if method == "Histogram Eşitleme":
        enhanced_l = cv2.equalizeHist(l)
        amount = strength / 100.0
        result_l = cv2.addWeighted(l, 1 - amount, enhanced_l, amount, 0)
    else:
        clahe = cv2.createCLAHE(
            clipLimit=clip_limit,
            tileGridSize=(8, 8)
        )
        result_l = clahe.apply(l)

    return cv2.cvtColor(
        cv2.merge((result_l, a, b)),
        cv2.COLOR_LAB2RGB
    )


def apply_noise(image, noise_type, amount):
    if noise_type == "Yok" or amount == 0:
        return image.copy()

    result = image.copy()

    if noise_type == "Tuz-Biber Gürültüsü":
        probability = amount / 1000.0
        random_values = np.random.random(image.shape[:2])
        result[random_values < probability / 2] = 0
        result[random_values > 1 - probability / 2] = 255

    elif noise_type == "Gauss Gürültüsü":
        noise = np.random.normal(0, amount, image.shape)
        result = np.clip(
            image.astype(np.float32) + noise, 0, 255
        ).astype(np.uint8)

    return result


def apply_denoise(image, method):
    if method == "Mean":
        return cv2.blur(image, (5, 5))
    if method == "Gaussian":
        return cv2.GaussianBlur(image, (5, 5), 0)
    if method == "Median":
        return cv2.medianBlur(image, 5)
    if method == "Bilateral":
        return cv2.bilateralFilter(image, 9, 75, 75)
    return image.copy()


def apply_effect(image, effect_name):
    if effect_name == "Keskinleştirme":
        kernel = np.array([
            [0, -1, 0],
            [-1, 5, -1],
            [0, -1, 0]
        ])
        return cv2.filter2D(image, -1, kernel)

    if effect_name == "Karakalem":
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        inverted = 255 - gray
        blurred = cv2.GaussianBlur(inverted, (21, 21), 0)
        sketch = cv2.divide(gray, 255 - blurred, scale=256)
        return cv2.cvtColor(sketch, cv2.COLOR_GRAY2RGB)

    if effect_name == "Karikatür":
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        smooth = cv2.medianBlur(gray, 7)
        edges = cv2.adaptiveThreshold(
            smooth, 255,
            cv2.ADAPTIVE_THRESH_MEAN_C,
            cv2.THRESH_BINARY, 9, 9
        )
        color = cv2.bilateralFilter(image, 9, 250, 250)
        edges_rgb = cv2.cvtColor(edges, cv2.COLOR_GRAY2RGB)
        return cv2.bitwise_and(color, edges_rgb)

    return image.copy()


def apply_photo_filter(image, filter_name):
    if filter_name == "Normal":
        return image.copy()

    if filter_name == "Gri Tonlama":
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)

    if filter_name in ["Kırmızı Kanal", "Yeşil Kanal", "Mavi Kanal"]:
        channel_index = {
            "Kırmızı Kanal": 0,
            "Yeşil Kanal": 1,
            "Mavi Kanal": 2
        }[filter_name]

        result = np.zeros_like(image)
        result[:, :, channel_index] = image[:, :, channel_index]
        return result

    if filter_name.startswith("HSV"):
        hsv = cv2.cvtColor(image, cv2.COLOR_RGB2HSV)
        h, s, v = cv2.split(hsv)

        if "H Kanalı" in filter_name:
            return cv2.cvtColor(
                cv2.merge((
                    h,
                    np.full_like(s, 255),
                    np.full_like(v, 255)
                )),
                cv2.COLOR_HSV2RGB
            )

        if "S Kanalı" in filter_name:
            return cv2.cvtColor(s, cv2.COLOR_GRAY2RGB)

        if "V Kanalı" in filter_name:
            return cv2.cvtColor(v, cv2.COLOR_GRAY2RGB)

    return apply_effect(image, filter_name)


def adjust_captured_photo(
    image,
    filter_name,
    brightness,
    contrast,
    saturation,
    hue
):
    result = apply_photo_filter(image, filter_name)
    result = apply_brightness_contrast(result, brightness, contrast)

    hsv = cv2.cvtColor(result, cv2.COLOR_RGB2HSV)
    h, s, v = cv2.split(hsv)

    h = (h.astype(np.int16) + hue) % 180
    s = np.clip(
        s.astype(np.float32) * saturation / 100,
        0, 255
    ).astype(np.uint8)

    adjusted = cv2.merge((h.astype(np.uint8), s, v))
    return cv2.cvtColor(adjusted, cv2.COLOR_HSV2RGB)


def process_photo(
    image,
    brightness=0,
    contrast=1.0,
    gamma=1.0,
    enhancement="Yok",
    equalization_strength=100,
    clahe_limit=2.0,
    rotation="Yok",
    mirror="Yok",
    resize_enabled=False,
    resize_width=800,
    resize_height=600,
    keep_ratio=True,
    interpolation_name="Otomatik",
    noise_type="Yok",
    noise_amount=10,
    denoise_type="Yok",
    effect="Normal"
):
    result = apply_brightness_contrast(image, brightness, contrast)
    result = apply_gamma(result, gamma)

    if rotation == "90° Saat Yönünde":
        result = cv2.rotate(result, cv2.ROTATE_90_CLOCKWISE)
    elif rotation == "180°":
        result = cv2.rotate(result, cv2.ROTATE_180)
    elif rotation == "90° Saat Yönünün Tersine":
        result = cv2.rotate(result, cv2.ROTATE_90_COUNTERCLOCKWISE)

    if mirror == "Yatay":
        result = cv2.flip(result, 1)
    elif mirror == "Dikey":
        result = cv2.flip(result, 0)
    elif mirror == "Yatay ve Dikey":
        result = cv2.flip(result, -1)

    if resize_enabled:
        if keep_ratio:
            ratio = min(
                resize_width / result.shape[1],
                resize_height / result.shape[0]
            )
            new_width = max(1, int(result.shape[1] * ratio))
            new_height = max(1, int(result.shape[0] * ratio))
        else:
            new_width = int(resize_width)
            new_height = int(resize_height)

        methods = {
            "Nearest Neighbor": cv2.INTER_NEAREST,
            "Bilinear": cv2.INTER_LINEAR,
            "Bicubic": cv2.INTER_CUBIC,
            "Lanczos": cv2.INTER_LANCZOS4
        }

        if interpolation_name == "Otomatik":
            interpolation = (
                cv2.INTER_AREA
                if new_width < result.shape[1] or new_height < result.shape[0]
                else cv2.INTER_CUBIC
            )
        else:
            interpolation = methods[interpolation_name]

        result = cv2.resize(
            result, (new_width, new_height),
            interpolation=interpolation
        )

    result = apply_enhancement(
        result, enhancement, equalization_strength, clahe_limit
    )
    result = apply_noise(result, noise_type, noise_amount)
    result = apply_denoise(result, denoise_type)
    result = apply_effect(result, effect)

    return result


# ==================================================
# WEBCAM FOTOĞRAFI GERİ AL / YİNELE
# ==================================================

CAPTURE_DEFAULTS = {
    "capture_brightness": 0,
    "capture_contrast": 1.0,
    "capture_saturation": 100,
    "capture_hue": 0
}


def get_capture_settings():
    return {
        key: st.session_state.get(key, value)
        for key, value in CAPTURE_DEFAULTS.items()
    }


def record_capture_history():
    previous = st.session_state.get("_capture_last_settings")
    if previous is None:
        return

    current = get_capture_settings()

    if current != previous:
        history = st.session_state.get("_capture_undo", [])
        history.append(previous.copy())
        st.session_state["_capture_undo"] = history[-30:]
        st.session_state["_capture_redo"] = []
        st.session_state["_capture_last_settings"] = current.copy()


def restore_capture_undo():
    history = st.session_state.get("_capture_undo", [])
    if not history:
        return

    current = get_capture_settings()
    redo_history = st.session_state.get("_capture_redo", [])
    redo_history.append(current.copy())
    st.session_state["_capture_redo"] = redo_history

    previous = history.pop()
    st.session_state["_capture_undo"] = history

    for key, value in previous.items():
        st.session_state[key] = value

    st.session_state["_capture_last_settings"] = previous.copy()


def restore_capture_redo():
    history = st.session_state.get("_capture_redo", [])
    if not history:
        return

    current = get_capture_settings()
    undo_history = st.session_state.get("_capture_undo", [])
    undo_history.append(current.copy())
    st.session_state["_capture_undo"] = undo_history

    next_settings = history.pop()
    st.session_state["_capture_redo"] = history

    for key, value in next_settings.items():
        st.session_state[key] = value

    st.session_state["_capture_last_settings"] = next_settings.copy()


# ==================================================
# ANA FOTOĞRAF GERİ AL / YİNELE
# ==================================================

SETTING_DEFAULTS = {
    "brightness": 0,
    "contrast": 1.0,
    "gamma": 1.0,
    "enhancement": "Yok",
    "equalization_strength": 100,
    "clahe_limit": 2.0,
    "color_mode": "RGB",
    "hsv_channel": "V - Parlaklık",
    "h_adjust": 0,
    "s_adjust": 100,
    "v_adjust": 100,
    "crop_enabled": False,
    "rotation": "Yok",
    "mirror": "Yok",
    "resize_enabled": False,
    "resize_width": 800,
    "resize_height": 600,
    "keep_ratio": True,
    "interpolation_name": "Otomatik",
    "histogram_mode": "RGB",
    "effect": "Normal",
    "noise_type": "Yok",
    "noise_amount": 10,
    "denoise_type": "Yok"
}

for key, value in SETTING_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value


def get_settings():
    return {
        key: st.session_state.get(key, value)
        for key, value in SETTING_DEFAULTS.items()
    }


def record_history():
    previous = st.session_state.get("_last_settings")
    if previous is None:
        return

    current = get_settings()

    if current != previous:
        history = st.session_state.get("_undo_settings", [])
        history.append(previous.copy())
        st.session_state["_undo_settings"] = history[-30:]
        st.session_state["_redo_settings"] = []


def restore_undo():
    history = st.session_state.get("_undo_settings", [])
    if not history:
        return

    current = get_settings()
    redo_history = st.session_state.get("_redo_settings", [])
    redo_history.append(current.copy())
    st.session_state["_redo_settings"] = redo_history

    previous = history.pop()
    st.session_state["_undo_settings"] = history

    for key, value in previous.items():
        st.session_state[key] = value

    st.session_state["_last_settings"] = previous.copy()


def restore_redo():
    history = st.session_state.get("_redo_settings", [])
    if not history:
        return

    current = get_settings()
    undo_history = st.session_state.get("_undo_settings", [])
    undo_history.append(current.copy())
    st.session_state["_undo_settings"] = undo_history

    next_settings = history.pop()
    st.session_state["_redo_settings"] = history

    for key, value in next_settings.items():
        st.session_state[key] = value

    st.session_state["_last_settings"] = next_settings.copy()


# ==================================================
# ANA FOTOĞRAF YÜKLEME
# ==================================================

uploaded_file = st.file_uploader(
    "Düzenlemek istediğin fotoğrafı yükle",
    type=["jpg", "jpeg", "png"],
    key="main_upload"
)

if uploaded_file is not None:

    original = Image.open(uploaded_file).convert("RGB")
    original_np = np.array(original)
    upload_id = hashlib.sha256(original_np.tobytes()).hexdigest()

    if st.session_state.get("_history_upload_id") != upload_id:
        st.session_state["_history_upload_id"] = upload_id
        st.session_state["_undo_settings"] = []
        st.session_state["_redo_settings"] = []
        st.session_state["_last_settings"] = get_settings()

    st.divider()
    st.subheader("↩️ Düzenleme Geçmişi")

    undo_col, redo_col, info_col = st.columns([1, 1, 2])

    with undo_col:
        st.button(
            "↩️ Geri Al",
            disabled=len(st.session_state.get("_undo_settings", [])) == 0,
            use_container_width=True,
            on_click=restore_undo
        )

    with redo_col:
        st.button(
            "↪️ Yinele",
            disabled=len(st.session_state.get("_redo_settings", [])) == 0,
            use_container_width=True,
            on_click=restore_redo
        )

    with info_col:
        st.caption(
            f"Geri alınabilir işlem: "
            f"{len(st.session_state.get('_undo_settings', []))}"
        )

    tabs = st.tabs([
        "☀️ Işık",
        "🎨 Renk",
        "✂️ Kırp ve Boyutlandır",
        "📊 Histogram",
        "✨ Efektler",
        "🔇 Gürültü ve Temizleme",
        "👥 Grup Özellikleri",
        "💾 Kaydet"
    ])

    # ==================================================
    # 1. IŞIK
    # ==================================================

    with tabs[0]:
        st.header("☀️ Işık ve Görüntü İyileştirme")

        st.slider(
            "Parlaklık", -100, 100,
            key="brightness", on_change=record_history
        )

        st.slider(
            "Kontrast", 0.5, 3.0, step=0.1,
            key="contrast", on_change=record_history
        )

        st.slider(
            "Gamma", 0.1, 3.0, step=0.1,
            key="gamma", on_change=record_history
        )

        enhancement = st.selectbox(
            "Histogram İyileştirme",
            ["Yok", "Histogram Eşitleme", "CLAHE"],
            key="enhancement", on_change=record_history
        )

        if enhancement == "Histogram Eşitleme":
            st.slider(
                "Histogram Eşitleme Seviyesi",
                0, 100,
                key="equalization_strength",
                on_change=record_history
            )

        elif enhancement == "CLAHE":
            st.slider(
                "CLAHE Clip Limit",
                1.0, 10.0, step=0.5,
                key="clahe_limit", on_change=record_history
            )

    # ==================================================
    # 2. RENK
    # ==================================================

    with tabs[1]:
        st.header("🎨 Renk ve Kanal İşlemleri")

        color_mode = st.selectbox(
            "Görüntüleme Modu",
            [
                "RGB", "HSV", "Gri Tonlama",
                "Kırmızı Kanal", "Yeşil Kanal", "Mavi Kanal"
            ],
            key="color_mode", on_change=record_history
        )

        if color_mode == "HSV":
            hsv_channel = st.selectbox(
                "Düzenlemek istediğin kanalı seç",
                ["H - Renk Tonu", "S - Doygunluk", "V - Parlaklık"],
                key="hsv_channel", on_change=record_history
            )

            if hsv_channel.startswith("H"):
                st.slider(
                    "H kanalını değiştir", -90, 90,
                    key="h_adjust", on_change=record_history
                )
            elif hsv_channel.startswith("S"):
                st.slider(
                    "S kanalının doygunluğu", 0, 200,
                    key="s_adjust", on_change=record_history
                )
            else:
                st.slider(
                    "V kanalının parlaklığı", 0, 200,
                    key="v_adjust", on_change=record_history
                )

    # ==================================================
    # 3. KIRPMA VE BOYUTLANDIRMA
    # ==================================================

    with tabs[2]:
        st.header("✂️ Kırp ve Boyutlandır")

        crop_enabled = st.checkbox(
            "Fotoğrafı kırpmak istiyorum",
            key="crop_enabled", on_change=record_history
        )

        cropped_image = original

        if crop_enabled:
            st.info("Fotoğraf üzerinde fareyle kırpma alanını seç.")
            cropped_image = st_cropper(
                original,
                realtime_update=True,
                box_color="#00A6FF",
                aspect_ratio=None,
                return_type="image"
            )

            if cropped_image is None:
                cropped_image = original

        st.selectbox(
            "Döndürme",
            [
                "Yok", "90° Saat Yönünde", "180°",
                "90° Saat Yönünün Tersine"
            ],
            key="rotation", on_change=record_history
        )

        st.selectbox(
            "Aynalama",
            ["Yok", "Yatay", "Dikey", "Yatay ve Dikey"],
            key="mirror", on_change=record_history
        )

        st.checkbox(
            "Boyutlandırma yapmak istiyorum",
            key="resize_enabled", on_change=record_history
        )

        if st.session_state.resize_enabled:
            st.checkbox(
                "En-boy oranını koru",
                key="keep_ratio", on_change=record_history
            )

            st.number_input(
                "Yeni genişlik", 1, 5000,
                key="resize_width", on_change=record_history
            )

            st.number_input(
                "Yeni yükseklik", 1, 5000,
                key="resize_height", on_change=record_history
            )

            st.selectbox(
                "Boyutlandırma yöntemi",
                [
                    "Otomatik", "Nearest Neighbor",
                    "Bilinear", "Bicubic", "Lanczos"
                ],
                key="interpolation_name", on_change=record_history
            )

    # ==================================================
    # 4. HISTOGRAM
    # ==================================================

    with tabs[3]:
        st.header("📊 Histogram Analizi")

        st.selectbox(
            "Histogram türü",
            ["RGB", "Gri Tonlama", "HSV"],
            key="histogram_mode", on_change=record_history
        )

    # ==================================================
    # 5. EFEKTLER
    # ==================================================

    with tabs[4]:
        st.header("✨ Fotoğraf Efektleri")

        st.selectbox(
            "Efekt seç",
            ["Normal", "Keskinleştirme", "Karakalem", "Karikatür"],
            key="effect", on_change=record_history
        )

    # ==================================================
    # 6. GÜRÜLTÜ VE TEMİZLEME
    # ==================================================

    with tabs[5]:
        st.header("🔇 Gürültü Ekleme ve Temizleme")

        st.selectbox(
            "Gürültü türü",
            ["Yok", "Tuz-Biber Gürültüsü", "Gauss Gürültüsü"],
            key="noise_type", on_change=record_history
        )

        st.slider(
            "Gürültü miktarı", 0, 100,
            key="noise_amount", on_change=record_history
        )

        st.selectbox(
            "Gürültü temizleme yöntemi",
            ["Yok", "Mean", "Gaussian", "Median", "Bilateral"],
            key="denoise_type", on_change=record_history
        )

    # ==================================================
    # AYARLARI OKU
    # ==================================================

    brightness = st.session_state.brightness
    contrast = st.session_state.contrast
    gamma = st.session_state.gamma
    enhancement = st.session_state.enhancement
    equalization_strength = st.session_state.equalization_strength
    clahe_limit = st.session_state.clahe_limit
    color_mode = st.session_state.color_mode
    hsv_channel = st.session_state.hsv_channel
    h_adjust = st.session_state.h_adjust
    s_adjust = st.session_state.s_adjust
    v_adjust = st.session_state.v_adjust
    rotation = st.session_state.rotation
    mirror = st.session_state.mirror
    resize_enabled = st.session_state.resize_enabled
    resize_width = st.session_state.resize_width
    resize_height = st.session_state.resize_height
    keep_ratio = st.session_state.keep_ratio
    interpolation_name = st.session_state.interpolation_name
    effect = st.session_state.effect
    noise_type = st.session_state.noise_type
    noise_amount = st.session_state.noise_amount
    denoise_type = st.session_state.denoise_type
    histogram_mode = st.session_state.histogram_mode

    # ==================================================
    # FOTOĞRAFI İŞLE
    # ==================================================

    crop_np = np.array(cropped_image.convert("RGB"))

    light_image = apply_brightness_contrast(
        crop_np, brightness, contrast
    )
    light_image = apply_gamma(light_image, gamma)

    if rotation == "90° Saat Yönünde":
        light_image = cv2.rotate(
            light_image, cv2.ROTATE_90_CLOCKWISE
        )
    elif rotation == "180°":
        light_image = cv2.rotate(
            light_image, cv2.ROTATE_180
        )
    elif rotation == "90° Saat Yönünün Tersine":
        light_image = cv2.rotate(
            light_image, cv2.ROTATE_90_COUNTERCLOCKWISE
        )

    if mirror == "Yatay":
        light_image = cv2.flip(light_image, 1)
    elif mirror == "Dikey":
        light_image = cv2.flip(light_image, 0)
    elif mirror == "Yatay ve Dikey":
        light_image = cv2.flip(light_image, -1)

    if resize_enabled:
        if keep_ratio:
            ratio = min(
                resize_width / light_image.shape[1],
                resize_height / light_image.shape[0]
            )
            new_width = max(1, int(light_image.shape[1] * ratio))
            new_height = max(1, int(light_image.shape[0] * ratio))
        else:
            new_width = resize_width
            new_height = resize_height

        methods = {
            "Nearest Neighbor": cv2.INTER_NEAREST,
            "Bilinear": cv2.INTER_LINEAR,
            "Bicubic": cv2.INTER_CUBIC,
            "Lanczos": cv2.INTER_LANCZOS4
        }

        if interpolation_name == "Otomatik":
            interpolation = (
                cv2.INTER_AREA
                if new_width < light_image.shape[1]
                or new_height < light_image.shape[0]
                else cv2.INTER_CUBIC
            )
        else:
            interpolation = methods[interpolation_name]

        light_image = cv2.resize(
            light_image, (new_width, new_height),
            interpolation=interpolation
        )

    enhanced_image = apply_enhancement(
        light_image, enhancement,
        equalization_strength, clahe_limit
    )

    noisy_image = apply_noise(
        enhanced_image, noise_type, noise_amount
    )

    denoised_image = apply_denoise(noisy_image, denoise_type)

    # ==================================================
    # HSV İŞLEMLERİ
    # ==================================================

    hsv_image = cv2.cvtColor(
        denoised_image, cv2.COLOR_RGB2HSV
    )
    h_channel, s_channel, v_channel = cv2.split(hsv_image)
    adjusted_hsv = hsv_image.copy()

    if color_mode == "HSV":
        if hsv_channel.startswith("H"):
            adjusted_hsv[:, :, 0] = (
                adjusted_hsv[:, :, 0].astype(np.int16) + h_adjust
            ) % 180

        elif hsv_channel.startswith("S"):
            adjusted_hsv[:, :, 1] = np.clip(
                adjusted_hsv[:, :, 1].astype(np.float32)
                * s_adjust / 100,
                0, 255
            ).astype(np.uint8)

        else:
            adjusted_hsv[:, :, 2] = np.clip(
                adjusted_hsv[:, :, 2].astype(np.float32)
                * v_adjust / 100,
                0, 255
            ).astype(np.uint8)

    hsv_adjusted_rgb = cv2.cvtColor(
        adjusted_hsv, cv2.COLOR_HSV2RGB
    )

    # ==================================================
    # RENK KANALLARI
    # ==================================================

    red, green, blue = cv2.split(denoised_image)

    red_view = np.zeros_like(denoised_image)
    red_view[:, :, 0] = red

    green_view = np.zeros_like(denoised_image)
    green_view[:, :, 1] = green

    blue_view = np.zeros_like(denoised_image)
    blue_view[:, :, 2] = blue

    if color_mode == "HSV":
        display_image = apply_effect(hsv_adjusted_rgb, effect)

    elif color_mode == "Gri Tonlama":
        gray = cv2.cvtColor(
            denoised_image, cv2.COLOR_RGB2GRAY
        )
        gray_rgb = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
        display_image = apply_effect(gray_rgb, effect)

    elif color_mode == "Kırmızı Kanal":
        display_image = apply_effect(red_view, effect)

    elif color_mode == "Yeşil Kanal":
        display_image = apply_effect(green_view, effect)

    elif color_mode == "Mavi Kanal":
        display_image = apply_effect(blue_view, effect)

    else:
        display_image = apply_effect(denoised_image, effect)

    st.session_state["_last_settings"] = get_settings()

    # ==================================================
    # IŞIK SONUCU
    # ==================================================

    with tabs[0]:
        st.subheader("Orijinal ve Düzenlenmiş Fotoğraf")
        c1, c2 = st.columns(2)

        with c1:
            st.image(
                original_np,
                caption="Orijinal Fotoğraf",
                use_container_width=True
            )

        with c2:
            st.image(
                enhanced_image,
                caption="Düzenlenmiş Fotoğraf",
                use_container_width=True
            )

    # ==================================================
    # RENK SONUCU
    # ==================================================

    with tabs[1]:

        if color_mode == "RGB":
            st.subheader("RGB Renk Kanalları")
            c1, c2, c3 = st.columns(3)

            with c1:
                st.image(red_view, caption="Kırmızı Kanal", use_container_width=True)

            with c2:
                st.image(green_view, caption="Yeşil Kanal", use_container_width=True)

            with c3:
                st.image(blue_view, caption="Mavi Kanal", use_container_width=True)

            st.divider()
            st.subheader("Orijinal ve Düzenlenmiş Fotoğraf")
            c1, c2 = st.columns(2)

            with c1:
                st.image(original_np, caption="Orijinal Fotoğraf", use_container_width=True)

            with c2:
                st.image(display_image, caption="Düzenlenmiş Fotoğraf", use_container_width=True)

        elif color_mode == "HSV":
            st.subheader("HSV Renk Kanalları")

            h_view = cv2.cvtColor(
                cv2.merge((
                    h_channel,
                    np.full_like(s_channel, 255),
                    np.full_like(v_channel, 255)
                )),
                cv2.COLOR_HSV2RGB
            )

            s_view = cv2.cvtColor(
                cv2.merge((
                    np.zeros_like(s_channel),
                    s_channel,
                    np.full_like(v_channel, 255)
                )),
                cv2.COLOR_HSV2RGB
            )

            v_view = cv2.cvtColor(v_channel, cv2.COLOR_GRAY2RGB)

            c1, c2, c3, c4 = st.columns(4)

            with c1:
                st.image(original_np, caption="Orijinal Fotoğraf", use_container_width=True)

            with c2:
                st.image(h_view, caption="H - Renk Tonu", use_container_width=True)

            with c3:
                st.image(s_view, caption="S - Doygunluk", use_container_width=True)

            with c4:
                st.image(v_view, caption="V - Parlaklık", use_container_width=True)

            st.divider()
            st.subheader("Seçilen Kanalın Düzenlenmiş Hali")

            if hsv_channel.startswith("H"):
                selected = adjusted_hsv[:, :, 0]
                selected_view = cv2.cvtColor(
                    cv2.merge((
                        selected,
                        np.full_like(selected, 255),
                        np.full_like(selected, 255)
                    )),
                    cv2.COLOR_HSV2RGB
                )
            elif hsv_channel.startswith("S"):
                selected = adjusted_hsv[:, :, 1]
                selected_view = cv2.cvtColor(
                    cv2.merge((
                        np.zeros_like(selected),
                        selected,
                        np.full_like(selected, 255)
                    )),
                    cv2.COLOR_HSV2RGB
                )
            else:
                selected = adjusted_hsv[:, :, 2]
                selected_view = cv2.cvtColor(selected, cv2.COLOR_GRAY2RGB)

            c1, c2 = st.columns(2)

            with c1:
                st.image(denoised_image, caption="Kanal Ayarı Öncesi Fotoğraf", use_container_width=True)

            with c2:
                st.image(selected_view, caption="Düzenlenmiş Kanal", use_container_width=True)

            st.subheader("HSV Ayarları Uygulanmış Fotoğraf")
            st.image(display_image, caption="HSV Düzenlenmiş Fotoğraf", use_container_width=True)

        elif color_mode in ["Kırmızı Kanal", "Yeşil Kanal", "Mavi Kanal"]:
            st.subheader("Tek Renk Kanalı")

            index = {
                "Kırmızı Kanal": 0,
                "Yeşil Kanal": 1,
                "Mavi Kanal": 2
            }[color_mode]

            channel = denoised_image[:, :, index]
            gray_view = cv2.cvtColor(channel, cv2.COLOR_GRAY2RGB)

            channel_views = {
                "Kırmızı Kanal": red_view,
                "Yeşil Kanal": green_view,
                "Mavi Kanal": blue_view
            }

            c1, c2, c3 = st.columns(3)

            with c1:
                st.image(original_np, caption="Orijinal Fotoğraf", use_container_width=True)

            with c2:
                st.image(channel_views[color_mode], caption=color_mode, use_container_width=True)

            with c3:
                st.image(gray_view, caption="Gri Yoğunluk Görüntüsü", use_container_width=True)

            st.divider()
            st.subheader("Kanal Üzerinde Düzenleme Sonucu")
            st.image(display_image, caption="Düzenlenmiş Kanal Görüntüsü", use_container_width=True)

        else:
            st.subheader("Gri Tonlama")
            gray = cv2.cvtColor(denoised_image, cv2.COLOR_RGB2GRAY)
            gray_rgb = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)

            c1, c2 = st.columns(2)

            with c1:
                st.image(original_np, caption="Orijinal Fotoğraf", use_container_width=True)

            with c2:
                st.image(display_image, caption="Gri Tonlama", use_container_width=True)

    # ==================================================
    # KIRPMA SONUCU
    # ==================================================

    with tabs[2]:
        st.subheader("Orijinal ve Düzenlenmiş Fotoğraf")
        c1, c2 = st.columns(2)

        with c1:
            st.image(original_np, caption="Orijinal Fotoğraf", use_container_width=True)

        with c2:
            st.image(light_image, caption="Kırpılmış / Döndürülmüş / Boyutlandırılmış Fotoğraf", use_container_width=True)

    # ==================================================
    # HISTOGRAM SONUCU
    # ==================================================

    with tabs[3]:
        st.subheader("Histogram Grafiği")
        fig, ax = plt.subplots(figsize=(10, 4))

        if histogram_mode == "RGB":
            for i, color in enumerate(["red", "green", "blue"]):
                hist = cv2.calcHist([denoised_image], [i], None, [256], [0, 256])
                ax.plot(hist, color=color, label=color.capitalize())

            ax.set_title("RGB Histogramı")
            ax.legend()

        elif histogram_mode == "Gri Tonlama":
            gray = cv2.cvtColor(denoised_image, cv2.COLOR_RGB2GRAY)
            ax.hist(gray.ravel(), bins=256, range=[0, 256])
            ax.set_title("Gri Tonlama Histogramı")

        else:
            hsv = cv2.cvtColor(denoised_image, cv2.COLOR_RGB2HSV)

            for i, color in enumerate(["orange", "green", "blue"]):
                hist = cv2.calcHist([hsv], [i], None, [256], [0, 256])
                ax.plot(hist, color=color, label=["H", "S", "V"][i])

            ax.set_title("HSV Histogramı")
            ax.legend()

        ax.set_xlabel("Piksel Değeri")
        ax.set_ylabel("Piksel Sayısı")
        st.pyplot(fig)
        plt.close(fig)

    # ==================================================
    # EFEKT SONUCU
    # ==================================================

    with tabs[4]:
        st.subheader("Orijinal ve Efekt Uygulanmış Fotoğraf")
        c1, c2 = st.columns(2)

        with c1:
            st.image(original_np, caption="Orijinal Fotoğraf", use_container_width=True)

        with c2:
            st.image(display_image, caption=effect + " Efekti", use_container_width=True)

    # ==================================================
    # GÜRÜLTÜ SONUCU
    # ==================================================

    with tabs[5]:
        st.subheader("Gürültü İşleme Sonuçları")
        c1, c2, c3 = st.columns(3)

        with c1:
            st.image(enhanced_image, caption="Temiz Görüntü", use_container_width=True)

        with c2:
            st.image(noisy_image, caption="Gürültülü Görüntü", use_container_width=True)

        with c3:
            st.image(denoised_image, caption="Temizlenmiş Görüntü", use_container_width=True)

        if noise_type != "Yok":
            mse = np.mean(
                (
                    enhanced_image.astype(np.float32)
                    - denoised_image.astype(np.float32)
                ) ** 2
            )

            psnr = float("inf") if mse == 0 else 10 * np.log10(255 ** 2 / mse)

            st.metric(
                "PSNR Değeri",
                "∞" if np.isinf(psnr) else f"{psnr:.2f} dB"
            )

    # ==================================================
    # 7. GRUP ÖZELLİKLERİ
    # ==================================================

    with tabs[6]:
        st.header("👥 Grup Özellikleri")

        st.subheader("📷 Webcam'den Canlı Filtre Önizleme")
        st.write("Kameranı başlat, filtreyi seç ve istediğin anda fotoğraf çek.")

        webcam_effect = st.selectbox(
            "Canlı kamera filtresi",
            [
                "Normal", "Gri Tonlama", "Karakalem", "Karikatür",
                "Keskinleştirme", "Kırmızı Kanal", "Yeşil Kanal",
                "Mavi Kanal", "HSV - H Kanalı", "HSV - S Kanalı",
                "HSV - V Kanalı"
            ],
            key="webcam_effect"
        )

        class LiveFilterProcessor(VideoProcessorBase):
            def __init__(self):
                self.effect = "Normal"
                self.latest_frame = None
                self.lock = threading.Lock()

            def recv(self, frame):
                img = frame.to_ndarray(format="rgb24")

                with self.lock:
                    self.latest_frame = img.copy()
                    selected_effect = self.effect

                filtered = apply_photo_filter(img, selected_effect)

                return av.VideoFrame.from_ndarray(filtered, format="rgb24")

            def get_snapshot(self):
                with self.lock:
                    if self.latest_frame is None:
                        return None
                    return self.latest_frame.copy()

        webrtc_ctx = webrtc_streamer(
            key="live-photo-filter",
            video_processor_factory=LiveFilterProcessor,
            media_stream_constraints={"video": True, "audio": False},
            async_processing=True
        )

        if webrtc_ctx.video_processor:
            webrtc_ctx.video_processor.effect = webcam_effect

        st.caption(
            "Kamera görüntüsü canlı olarak gösterilir. "
            "Fotoğraf çekmek için aşağıdaki butonu kullan."
        )

        if st.button("📸 Fotoğraf Çek", use_container_width=True, key="capture_webcam_photo"):
            if webrtc_ctx.video_processor:
                captured = webrtc_ctx.video_processor.get_snapshot()

                if captured is not None:
                    st.session_state["webcam_captured_original"] = captured
                    st.session_state["webcam_captured_filter"] = webcam_effect

                    for key, value in CAPTURE_DEFAULTS.items():
                        st.session_state[key] = value

                    st.session_state["_capture_undo"] = []
                    st.session_state["_capture_redo"] = []
                    st.session_state["_capture_last_settings"] = get_capture_settings()

                    st.success("Fotoğraf başarıyla çekildi!")
                else:
                    st.warning("Henüz kamera görüntüsü alınmadı. Kamerayı başlatıp birkaç saniye bekle.")
            else:
                st.warning("Önce kamerayı başlat ve kamera izni ver.")

        if "webcam_captured_original" in st.session_state:
            captured_original = st.session_state["webcam_captured_original"]
            captured_filter = st.session_state.get("webcam_captured_filter", "Normal")

            st.divider()
            st.subheader("📷 Çekilen Fotoğrafı Düzenle")
            st.write("Fotoğrafı çektikten sonra aşağıdaki ayarları değiştirerek görüntünün görünümünü düzenleyebilirsin.")

            edit_col1, edit_col2 = st.columns(2)

            with edit_col1:
                st.slider("Parlaklık", -100, 100, key="capture_brightness", on_change=record_capture_history)
                st.slider("Kontrast", 0.5, 3.0, step=0.1, key="capture_contrast", on_change=record_capture_history)

            with edit_col2:
                st.slider("Doygunluk", 0, 200, key="capture_saturation", on_change=record_capture_history)
                st.slider("Renk Tonu", -90, 90, key="capture_hue", on_change=record_capture_history)

            undo_col, redo_col, info_col = st.columns([1, 1, 2])

            with undo_col:
                st.button(
                    "↩️ Geri Al",
                    key="capture_undo_button",
                    disabled=len(st.session_state.get("_capture_undo", [])) == 0,
                    use_container_width=True,
                    on_click=restore_capture_undo
                )

            with redo_col:
                st.button(
                    "↪️ Yinele",
                    key="capture_redo_button",
                    disabled=len(st.session_state.get("_capture_redo", [])) == 0,
                    use_container_width=True,
                    on_click=restore_capture_redo
                )

            with info_col:
                st.caption(f"Geri alınabilir işlem: {len(st.session_state.get('_capture_undo', []))}")

            captured_result = adjust_captured_photo(
                captured_original,
                captured_filter,
                st.session_state.get("capture_brightness", 0),
                st.session_state.get("capture_contrast", 1.0),
                st.session_state.get("capture_saturation", 100),
                st.session_state.get("capture_hue", 0)
            )

            st.divider()
            st.subheader("Orijinal ve Düzenlenmiş Fotoğraf")
            photo_col1, photo_col2 = st.columns(2)

            with photo_col1:
                st.image(captured_original, caption="Kameradan Çekilen Orijinal Fotoğraf", use_container_width=True)

            with photo_col2:
                st.image(captured_result, caption=f"{captured_filter} - Düzenlenmiş Fotoğraf", use_container_width=True)

            captured_buffer = BytesIO()
            Image.fromarray(captured_result).save(captured_buffer, format="PNG")

            st.download_button(
                "📥 Düzenlenmiş Fotoğrafı İndir",
                data=captured_buffer.getvalue(),
                file_name="kameradan_duzenlenmis_fotograf.png",
                mime="image/png",
                use_container_width=True,
                key="download_webcam_capture"
            )

            if st.button("🗑️ Çekilen Fotoğrafı Kaldır", key="clear_webcam_capture"):
                for key in [
                    "webcam_captured_original", "webcam_captured_filter",
                    "capture_brightness", "capture_contrast",
                    "capture_saturation", "capture_hue",
                    "_capture_last_settings", "_capture_undo", "_capture_redo"
                ]:
                    st.session_state.pop(key, None)
                st.rerun()

        st.divider()

        # ==================================================
        # TOPLU FOTOĞRAF İŞLEME
        # ==================================================

        st.subheader("📁 Fotoğraflara Toplu İşlem")
        st.write(
            "Birden fazla fotoğraf seçerek aynı düzenleme ayarlarını "
            "hepsine uygulayabilirsin. İşlem bittikten sonra fotoğrafları "
            "indirmeden önce tek tek önizleyebilirsin."
        )

        batch_files = st.file_uploader(
            "Toplu işlem için fotoğrafları seç",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True,
            key="batch_upload"
        )

        # Seçilen dosyaların değişip değişmediğini kontrol et
        batch_signature = tuple(
            (file.name, file.size) for file in batch_files
        ) if batch_files else ()

        if st.session_state.get("_batch_signature") != batch_signature:
            st.session_state["_batch_signature"] = batch_signature
            st.session_state.pop("batch_results", None)
            st.session_state.pop("batch_zip", None)

        if batch_files:
            st.write(f"Seçilen fotoğraf sayısı: **{len(batch_files)}**")

            if st.button(
                "🚀 Tüm Fotoğrafları İşle",
                use_container_width=True,
                key="process_batch_button"
            ):
                zip_buffer = BytesIO()
                results = []
                successful = 0
                progress = st.progress(0)
                status = st.empty()

                with zipfile.ZipFile(
                    zip_buffer, "w", zipfile.ZIP_DEFLATED
                ) as zip_file:

                    for index, file in enumerate(batch_files):
                        try:
                            image = Image.open(file).convert("RGB")
                            image_np = np.array(image)

                            processed = process_photo(
                                image_np,
                                brightness=brightness,
                                contrast=contrast,
                                gamma=gamma,
                                enhancement=enhancement,
                                equalization_strength=equalization_strength,
                                clahe_limit=clahe_limit,
                                rotation=rotation,
                                mirror=mirror,
                                resize_enabled=resize_enabled,
                                resize_width=resize_width,
                                resize_height=resize_height,
                                keep_ratio=keep_ratio,
                                interpolation_name=interpolation_name,
                                noise_type=noise_type,
                                noise_amount=noise_amount,
                                denoise_type=denoise_type,
                                effect=effect
                            )

                            image_bytes = BytesIO()
                            Image.fromarray(processed).save(image_bytes, format="PNG")
                            processed_bytes = image_bytes.getvalue()

                            safe_name = file.name.rsplit(".", 1)[0]
                            zip_file.writestr(
                                safe_name + "_duzenlenmis.png",
                                processed_bytes
                            )

                            # Önizleme için orijinal ve düzenlenmiş görüntüleri sakla
                            results.append({
                                "name": file.name,
                                "original": image_np,
                                "processed": processed,
                                "width": processed.shape[1],
                                "height": processed.shape[0],
                                "bytes": processed_bytes
                            })

                            successful += 1

                        except Exception as error:
                            st.warning(f"{file.name} işlenemedi: {error}")

                        progress.progress((index + 1) / len(batch_files))
                        status.write(f"İşleniyor: {index + 1}/{len(batch_files)}")

                st.session_state["batch_results"] = results
                st.session_state["batch_zip"] = zip_buffer.getvalue()
                st.success(
                    "Toplu işlem tamamlandı. "
                    f"Başarıyla işlenen fotoğraf: {successful}"
                )

        # ==================================================
        # TOPLU İŞLEM ÖNİZLEMELERİ
        # ==================================================

        if st.session_state.get("batch_results"):
            results = st.session_state["batch_results"]

            st.divider()
            st.subheader("🖼️ İşlenen Fotoğrafların Önizlemesi")
            st.write(
                "Aşağıdaki listeden bir fotoğraf seçerek orijinal ve "
                "düzenlenmiş hâlini yan yana inceleyebilirsin."
            )

            if results:
                selected_index = st.selectbox(
                    "Önizlemek istediğin fotoğrafı seç",
                    options=list(range(len(results))),
                    format_func=lambda i: results[i]["name"],
                    key="batch_preview_selection"
                )

                selected_result = results[selected_index]

                st.markdown(f"**Seçilen fotoğraf:** {selected_result['name']}")

                preview_col1, preview_col2 = st.columns(2)

                with preview_col1:
                    st.image(
                        selected_result["original"],
                        caption="Orijinal Fotoğraf",
                        use_container_width=True
                    )

                with preview_col2:
                    st.image(
                        selected_result["processed"],
                        caption="Düzenlenmiş Fotoğraf",
                        use_container_width=True
                    )

                st.caption(
                    f"Düzenlenmiş boyut: "
                    f"{selected_result['width']} × {selected_result['height']} piksel"
                )

                st.divider()
                st.subheader("Tüm Fotoğraflara Genel Bakış")

                for start in range(0, len(results), 2):
                    preview_cols = st.columns(2)

                    for offset, col in enumerate(preview_cols):
                        item_index = start + offset

                        if item_index < len(results):
                            item = results[item_index]

                            with col:
                                st.image(
                                    item["processed"],
                                    caption=f"{item['name']} - Düzenlenmiş",
                                    use_container_width=True
                                )

                st.divider()

                if st.session_state.get("batch_zip"):
                    st.download_button(
                        "📦 İşlenmiş Fotoğrafları ZIP Olarak İndir",
                        data=st.session_state["batch_zip"],
                        file_name="toplu_duzenlenmis_fotograflar.zip",
                        mime="application/zip",
                        use_container_width=True,
                        key="download_batch_zip"
                    )

    # ==================================================
    # 8. KAYDET
    # ==================================================

    with tabs[7]:
        st.header("💾 Fotoğrafı Kaydet")
        st.write("Düzenlediğin fotoğrafın son halini buradan indirebilirsin.")

        st.image(display_image, caption="Kaydedilecek Fotoğraf", use_container_width=True)

        output = BytesIO()
        Image.fromarray(display_image).save(output, format="PNG")

        st.download_button(
            "📥 Fotoğrafı PNG Olarak İndir",
            data=output.getvalue(),
            file_name="duzenlenmis_fotograf.png",
            mime="image/png",
            use_container_width=True
        )

else:
    st.info("Başlamak için yukarıdan bir fotoğraf yükle.")
    st.caption("Fotoğraf yükledikten sonra düzenleme sekmeleri açılacaktır.")
