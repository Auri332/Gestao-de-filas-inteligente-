from __future__ import annotations

from flask import Flask, jsonify, render_template, request  # type: ignore

from fila_bnb_gantt import run_simulacao


app = Flask(__name__, static_folder="static", template_folder="templates")


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/resultado")
def resultado_padrao():
    return jsonify(run_simulacao())


@app.post("/api/otimizar")
def otimizar_cenario():
    try:
        dados = request.get_json(silent=True) or {}
        return jsonify(run_simulacao(dados))
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
