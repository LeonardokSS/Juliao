from flask import Flask, request, jsonify
import speech_recognition as sp
import tempfile
import os
from pydub import AudioSegment
import openai

openai.api_key = "<YOUR API KEY>"

app = Flask(__name__)

def webm_to_wav(webm_path):
    wav_path = webm_path.replace(".webm", ".wav")
    audio = AudioSegment.from_file(webm_path, format="webm")
    audio = audio.set_channels(1).set_frame_rate(16000)
    audio.export(wav_path, format="wav")
    return wav_path

@app.route("/upload-audio", methods=["POST"])
def upload_audio():
    if "audio" not in request.files:
        return jsonify({"message": "Nenhum arquivo enviado"}), 400

    file = request.files["audio"]
    with tempfile.TemporaryDirectory() as tmpdir:
        webm_path = os.path.join(tmpdir, "audio.webm")
        file.save(webm_path)

        try:
            wav_path = webm_to_wav(webm_path)
        except Exception as e:
            return jsonify({"message": f"Erro ao converter áudio: {e}"}), 500

        recognizer = sp.Recognizer()
        with sp.AudioFile(wav_path) as source:
            audio_data = recognizer.record(source)

        try:
            texto = recognizer.recognize_google(audio_data, language="pt-BR")
        except sp.UnknownValueError:
            return jsonify({"message": "Não consegui entender o áudio."}), 200
        except sp.RequestError:
            return jsonify({"message": "Erro no serviço de reconhecimento."}), 502

        try:
            response = openai.Image.create(
                prompt=texto,
                n=1,
                size="1024x1024"
            )
            image_url = response['data'][0]['url']
            return jsonify({"message": f"Transcrito: {texto}", "image_url": image_url}), 200
        except Exception as e:
            return jsonify({"message": f"Erro ao gerar imagem: {e}"}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
