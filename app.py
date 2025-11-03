# app.py
from flask import Flask, request, jsonify, render_template
import speech_recognition as sr
import tempfile
import os
import openai
import logging

# configuração de logging para depuração
logging.basicConfig(level=logging.DEBUG)
app = Flask(__name__, static_folder="static", template_folder="templates")
app.logger.setLevel(logging.DEBUG)

# pegue a chave da OpenAI pela variável de ambiente (segurança)
openai.api_key = os.environ.get("OPENAI_API_KEY", "").strip()

# variável simples para armazenar o nome temporariamente (sem sessão)
ultimo_nome = None


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/upload-audio", methods=["POST"])
def upload_audio():
    global ultimo_nome
    app.logger.debug("Requisição /upload-audio recebida")

    if "audio" not in request.files:
        app.logger.debug("Campo 'audio' não presente no request")
        return jsonify({"message": "Nenhum arquivo enviado (campo 'audio' ausente)"}), 400

    file = request.files["audio"]
    filename = file.filename or "upload.wav"
    app.logger.debug("Arquivo recebido: filename=%s mimetype=%s", filename, file.mimetype)

    allowed_mimetypes = ("audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave")
    if not filename.lower().endswith(".wav") and file.mimetype not in allowed_mimetypes:
        app.logger.debug("Formato inválido recebido")
        return jsonify({"message": "Apenas arquivos WAV (PCM) são aceitos"}), 400

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, filename)
            file.save(path)
            app.logger.debug("Arquivo salvo temporariamente em %s", path)

            recognizer = sr.Recognizer()
            with sr.AudioFile(path) as source:
                # --- MELHORIA: calibra o ruído ambiente antes da captura ---
                app.logger.debug("Ajustando reconhecimento para ruído ambiente...")
                recognizer.adjust_for_ambient_noise(source, duration=2)
                app.logger.debug("Calibração concluída, capturando áudio...")
                audio_data = recognizer.record(source)

            try:
                texto = recognizer.recognize_google(audio_data, language="pt-BR")
                app.logger.debug("Transcrição obtida: %s", texto)
            except sr.UnknownValueError:
                app.logger.debug("SpeechRecognition não conseguiu entender o áudio")
                return jsonify({"message": "Não foi possível transcrever áudio"}), 200
            except sr.RequestError as e:
                app.logger.exception("Erro na API de reconhecimento")
                return jsonify({"message": f"Erro na API de reconhecimento: {e}"}), 500
            # --- ADIÇÃO AQUI ---
            # Se ainda não temos o nome da pessoa, consideramos que este é o nome
            if ultimo_nome is None:
                ultimo_nome = texto.strip().split(" ")[0]  # usa só o primeiro nome
                app.logger.debug("Nome registrado: %s", ultimo_nome)
                return jsonify({
                    "message": f"Olá, {ultimo_nome}! Agora me diga como seria o mundo perfeito na sua visão.",
                    "image_url": None
                }), 200

            # Caso já tenhamos o nome, agora a fala será usada para gerar a imagem
            else:
                prompt = f"Uma imagem que represente o mundo perfeito na visão de {ultimo_nome}: {texto}"
                app.logger.debug("Prompt gerado: %s", prompt)

                # Se não há chave, apenas retorna o texto
                if not openai.api_key:
                    app.logger.info("OpenAI API key ausente — retornando só a transcrição")
                    ultimo_nome = None  # reseta o ciclo
                    return jsonify({
                        "message": f"Transcrito (sem gerar imagem): {prompt}",
                        "image_url": None
                    }), 200

                try:
                    response = openai.images.generate(
                        model="gpt-image-1",
                        prompt=prompt,
                        size="1024x1024"
                    )
                    image_url = None
                    if hasattr(response, "data") and len(response.data) > 0 and hasattr(response.data[0], "url"):
                        image_url = response.data[0].url
                    elif isinstance(response, dict) and response.get("data"):
                        image_url = response["data"][0].get("url")
                    app.logger.debug("Imagem gerada: %s", image_url)

                    # Depois de gerar a imagem, limpa o nome para o próximo ciclo
                    nome_temp = ultimo_nome
                    ultimo_nome = None

                    return jsonify({
                        "message": f"{nome_temp} descreveu seu mundo perfeito: {texto}",
                        "image_url": image_url
                    }), 200

                except Exception as e:
                    app.logger.exception("Erro ao gerar imagem via OpenAI")
                    nome_temp = ultimo_nome
                    ultimo_nome = None
                    return jsonify({
                        "message": f"Transcrito (mas falha ao gerar imagem): {texto}. Erro: {e}",
                        "image_url": None
                    }), 500
    except Exception as e:
        app.logger.exception("Erro geral no processamento do upload")
        return jsonify({"message": f"Erro interno do servidor: {e}"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
