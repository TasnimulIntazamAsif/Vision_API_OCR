from flask import Flask, request, jsonify
from flask_cors import CORS
from flasgger import Swagger
from werkzeug.utils import secure_filename
import easyocr
import pytesseract
import cv2
import os
import re
import requests
import base64

# ------------------ Flask App ------------------
app = Flask(__name__)
CORS(app)
Swagger(app)

# ------------------ CONFIG ------------------
# Replace with your actual Google Cloud Vision API Key
VISION_API_KEY = "AIzaSyC0XASAWq_ux77A_d5U3AjQImF0dbgnYWE"
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# EasyOCR supports English + Bangla
easy_reader = easyocr.Reader(['en', 'bn'])


# ------------------ OCR FUNCTIONS ------------------

def ocr_with_google_vision(image_path):
    """OCR using Google Cloud Vision API Key"""
    if not VISION_API_KEY or "YOUR_GOOGLE" in VISION_API_KEY:
        return "Google Key Not Configured"

    with open(image_path, 'rb') as image_file:
        content = base64.b64encode(image_file.read()).decode('utf-8')

    url = f"https://vision.googleapis.com/v1/images:annotate?key={VISION_API_KEY}"
    payload = {
        "requests": [{
            "image": {"content": content},
            "features": [{"type": "TEXT_DETECTION"}]
        }]
    }

    response = requests.post(url, json=payload)
    if response.status_code == 200:
        results = response.json().get('responses', [{}])[0]
        return results.get('fullTextAnnotation', {}).get('text', '')
    return f"Error: {response.text}"


def ocr_with_tesseract(image_path):
    """OCR using Tesseract for English + Bangla"""
    try:
        image = cv2.imread(image_path)
        # Ensure image was loaded
        if image is None: return "Error: Could not read image"
        custom_config = r'--oem 3 --psm 6 -l eng+ben'
        return pytesseract.image_to_string(image, config=custom_config)
    except Exception as e:
        return str(e)


# ------------------ TEXT CLEANING ------------------
def clean_text_regex(text):
    """Keep Bangla + English letters, numbers, punctuation, spaces"""
    if not text: return ""
    # Regex for Bangla range (\u0980-\u09FF) and standard English
    text = re.sub(r"[^\u0980-\u09FFa-zA-Z0-9\s\.\,\-\(\)\/@:+<>]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# ------------------ ENDPOINTS ------------------

@app.route('/', methods=['GET'])
def home():
    return jsonify({"status": "Online", "engines": ["EasyOCR", "Tesseract", "GoogleVision"]})


@app.route('/process', methods=['POST'])
def process_document():
    """
    Process an image file with multiple OCR engines
    ---
    consumes:
      - multipart/form-data
    parameters:
      - name: image
        in: formData
        type: file
        required: true
    responses:
      200:
        description: OCR results
    """
    image_file = request.files.get('image')
    if not image_file:
        return jsonify({"error": "No image uploaded"}), 400

    filename = secure_filename(image_file.filename)
    image_path = os.path.join(UPLOAD_FOLDER, filename)

    try:
        image_file.save(image_path)

        # 1. EasyOCR
        easy_raw = "\n".join([t[1] for t in easy_reader.readtext(image_path)])

        # 2. Tesseract
        tess_raw = ocr_with_tesseract(image_path)

        # 3. Google Vision (Added)
        google_raw = ocr_with_google_vision(image_path)

        # Clean all
        return jsonify({
            "ocr_results": {
                "easyocr": {"raw": easy_raw, "cleaned": clean_text_regex(easy_raw)},
                "tesseract": {"raw": tess_raw, "cleaned": clean_text_regex(tess_raw)},
                "google_vision": {"raw": google_raw, "cleaned": clean_text_regex(google_raw)}
            },
            "best_guess_combined": clean_text_regex(f"{google_raw} {easy_raw}")
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    finally:
        # Guaranteed cleanup
        if os.path.exists(image_path):
            os.remove(image_path)


if __name__ == '__main__':
    app.run(debug=True, port=5000)