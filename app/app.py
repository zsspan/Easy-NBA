"""
Module responsible for initializing Flask app and b asic configs. This file
also contains major app_routes such as the home and delete app route.
"""

import os
import certifi
import pymysql

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, request, render_template, session, url_for
from flask_migrate import Migrate

# asbtraction
from .handler import handle_closest_player, handle_comp_dict, handle_comparison, handle_deletion_status, handle_kmeans, handle_player_data, handle_player_update
from .models.TableModels import db
from sqlalchemy import text


load_dotenv(override=True)
pymysql.install_as_MySQLdb()

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_SQLITE_URI = f"sqlite:///{os.path.join(BASE_DIR, 'instance', 'site.db')}"

app = Flask(__name__, template_folder="../templates", static_folder="../static")
app.secret_key = os.getenv("SECRET_KEY") or "easy-nba-session-secret"

db_uri = os.getenv("DATABASE_URL") or os.getenv("MYSQL_DB_URI") or DEFAULT_SQLITE_URI
app.config["SQLALCHEMY_DATABASE_URI"] = db_uri

engine_options = {"pool_pre_ping": True}
if not db_uri.startswith("sqlite"):
    engine_options["pool_recycle"] = 280
if "tidbcloud.com" in db_uri and "ssl_ca" not in db_uri:
    engine_options["connect_args"] = {"ssl": {"ca": certifi.where()}}

app.config["SQLALCHEMY_ENGINE_OPTIONS"] = engine_options
db.init_app(app)
migrate = Migrate(app, db)

# will need sessions later to keep data across pages

@app.route("/", methods=["GET", "POST"])
def home():
    reg = playoffs = player_info = user_input = player_obj = closest_player = None
    reset_name = request.args.get("reset")  # if app route is redirected by home

    if request.method == "POST":
        user_input = request.form.get("player", "").strip().title()
    elif reset_name:
        user_input = reset_name
    else:
        user_input = session.get("last_home_player")

    if user_input:
        received_data = handle_player_data(user_input)

        if received_data:
            player_obj, reg, playoffs, player_info = received_data
            session["last_home_player"] = user_input

            if player_obj:
                closest_player = handle_closest_player(player_obj.id)

    return render_template(
        "index.html",
        player_id=player_obj.id if player_obj is not None else None,
        reg=reg.to_html(classes="data") if reg is not None else None,
        playoffs=playoffs.to_html(classes="data") if playoffs is not None else None,
        player_info=player_info,
        closest_player=closest_player,
    )


@app.route("/update_player", methods=["POST"])
def update_player_route():
    data = request.get_json() or {}
    player_id = data.get("player_id")

    p_name, updated, detail = handle_player_update(player_id)
    if updated:
        return jsonify({"success": True, "player_name": p_name, "updated_at": detail})
    return jsonify({"success": False, "error": detail}), 400


@app.route("/delete_player", methods=["POST"])
def delete_player():
    data = request.get_json()  # extracts JSON data from the JS
    player_id = data.get("player_id")  # retrieves player_id from the JSON data

    p_name, deleted = handle_deletion_status(player_id)

    # performs deletion
    if deleted:
        return redirect(url_for('home', reset=p_name,))
    else:
        return jsonify({"error": "Player could not be found or deleted"})


@app.route("/compare", methods=["GET", "POST"])
def compare():
    player1_info, player2_info, player1_stats, player2_stats = {}, {}, {}, {}
    comp_df1, comp_df2 = None, None
    score = 0

    player1 = player2 = None
    if request.method == "POST":
        player1 = request.form.get("player1", "").strip()
        player2 = request.form.get("player2", "").strip()
    else:
        saved_pair = session.get("last_compare_players")
        if isinstance(saved_pair, list) and len(saved_pair) == 2:
            player1, player2 = saved_pair

    if player1 and player2:
        player1_info, player2_info, comp_df1, comp_df2, score = handle_comparison(player1, player2)
        player1_stats, player2_stats = handle_comp_dict(comp_df1, comp_df2)
        if comp_df1 is not None and comp_df2 is not None:
            session["last_compare_players"] = [player1, player2]

    return render_template(
        "compare.html",
        score=score,
        player1_info=player1_info,
        player2_info=player2_info,
        player1_stats=player1_stats,
        player2_stats=player2_stats,
        df1=comp_df1.to_html(classes="data") if comp_df1 is not None else None,
        df2=comp_df2.to_html(classes="data") if comp_df2 is not None else None,
    )


@app.route("/visualize", methods=["GET", "POST"])
def visualize():
    player_info = player_obj = closest_players = cluster = None
    scatter_data = []

    if request.method == "POST":
        user_input = request.form.get("player", "").strip().title()
    else:
        user_input = session.get("last_visualize_player")

    if user_input:
        received_data = handle_player_data(user_input)

        if received_data:
            player_obj, player_info = received_data[0], received_data[3]
            session["last_visualize_player"] = user_input

            if player_obj:
                closest_players = handle_closest_player(player_obj.id, 25)
                cluster, scatter_data = handle_kmeans(player_obj.id)

    return render_template(
        "visualize.html",
        player_id=player_obj.id if player_obj is not None else None,
        player_info=player_info,
        closest_players=closest_players,
        cluster=cluster,
        scatter_data=scatter_data,
    )


@app.route("/renderbg")
def renderbg():
    try:
        db.session.execute(text("SELECT 1"))
        print("DB and site dpeloyment timer reset")
        return redirect(url_for("home"))
    except Exception as e:
        return str(e), 500



with app.app_context():
    db.create_all()
