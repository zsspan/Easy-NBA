"""
Module for handling player data when first initializing and
using the app. Retrieves player information by calling functions
from DB module and accessing various fields
"""

import pandas as pd

from .awards import get_priority_awards
from .comparison import create_comp_df, create_comp_dict
from .data_cleaning import front_end_clean
from .database.db_operations import (
    add_player,
    convert_post_to_df,
    convert_reg_to_df,
    delete_player_from_id,
    format_updated_at,
    get_player_by_id,
    get_player_info,
    get_player_name,
    get_player_object,
    get_player_tables,
    get_player_updated_at,
    is_player_stale,
    update_master_player,
    update_player,
)
from .models.BasketballReference import BasketballReference
from .database.data_retrieval import PlayerInfo
from .similarity import get_closest_player, get_kmeans_cluster, get_similarity_score


def _scrape_player(query_name: str):
    """Scrapes fresh stats and info for a player from Basketball-Reference."""
    player_raw = BasketballReference(query_name)
    if not player_raw.soup:
        raise ValueError(f"Player '{query_name}' not found on Basketball-Reference")
    player = PlayerInfo(player_raw)
    reg, playoffs = player.reg, player.post
    player_info = player.get_player_info()
    return reg, playoffs, player_info


def _attach_metadata(player_obj, player_info: dict) -> dict:
    """Attaches priority awards and normalized last-updated timestamps."""
    player_info['priority_awards'] = get_priority_awards(player_info.get('awards', []))
    updated_at = get_player_updated_at(player_obj.id) if player_obj else None
    iso_str, display_str = format_updated_at(updated_at)
    player_info['updated_at_iso'] = iso_str
    player_info['updated_at_display'] = display_str
    return player_info


def handle_player_data(user_input, force_refresh: bool = False) -> tuple:
    player_lower = user_input.strip().lower()
    player_obj = get_player_object(player_lower)

    # player already in DB: reuse SQL if fresh, or auto-refresh in-place if stale
    if player_obj:
        refreshed = False
        if force_refresh or is_player_stale(player_obj):
            lookup_name = (
                player_obj.player_info.case_name
                if (player_obj.player_info and player_obj.player_info.case_name)
                else user_input
            )
            try:
                print(f"Cached data for '{lookup_name}' is stale; fetching updated stats...")
                reg, playoffs, player_info = _scrape_player(lookup_name)
                if update_player(player_obj, reg, playoffs, player_info):
                    refreshed = True
            except Exception as e:
                print(f"Auto-refresh failed for '{lookup_name}', falling back to cached DB data:", e)

        if not refreshed:
            print("Player is already in the database (using cached data)")
            reg_query, playoffs_query = get_player_tables(player_obj)
            reg, playoffs = convert_reg_to_df(reg_query), convert_post_to_df(playoffs_query)
            player_info = get_player_info(player_lower)

        player_info = _attach_metadata(player_obj, player_info)

    # player not in DB, scrape and WRITE
    else:
        try:
            reg, playoffs, player_info = _scrape_player(user_input)
            print("Player is NEW")
            add_player(player_lower, reg, playoffs, player_info)
            player_obj = get_player_object(player_lower)
            update_master_player(player_obj.id, reg)
            player_info = _attach_metadata(player_obj, player_info)
        except Exception as e:
            print("Sorry, the player couldn't be found:", e)
            return None

    reg, playoffs = front_end_clean(reg), front_end_clean(playoffs)
    return player_obj, reg, playoffs, player_info


def handle_player_update(player_id: int) -> tuple:
    """In-place refresh of an existing player by ID without deleting their Player row."""
    player_obj = get_player_by_id(player_id)
    if not player_obj:
        return None, False, "Player could not be found."

    lookup_name = (
        player_obj.player_info.case_name
        if (player_obj.player_info and player_obj.player_info.case_name)
        else player_obj.name
    )

    try:
        reg, playoffs, player_info = _scrape_player(lookup_name)
        updated = update_player(player_obj, reg, playoffs, player_info)
        if not updated:
            return player_obj.name, False, "Failed to save updated stats."
        updated_at = get_player_updated_at(player_obj.id)
        iso_str, _ = format_updated_at(updated_at)
        return player_obj.name, True, iso_str
    except Exception as e:
        print(f"Error refreshing player {player_id} ({lookup_name}):", e)
        return player_obj.name, False, str(e)


def handle_closest_player(id: int, num_players=3) -> str:
    if id is None:
        return None
    closest_players, scores = get_closest_player(id, num_players)
    if len(closest_players) == 0:
        return ['Oops! No similar player found :(']
    return closest_players


def handle_deletion_status(id: int) -> list[str, bool]:
    p_name = get_player_name(id)
    return [p_name, delete_player_from_id(id)]

# handles /compare, returns player dictionaries and aggregate dfs
def handle_comparison(p1: str, p2: str) -> dict:
    p1_info, p2_info = {}, {}
    comp_df1, comp_df2 = None, None
    score = 0

    p1_recv = handle_player_data(p1)
    p2_recv = handle_player_data(p2)

    # conditionally get players
    if p1_recv and p2_recv:
        # player 1 stuff
        p1_obj, reg1, playoffs1, p1_info = p1_recv
        df1 = reg1[reg1['Season']=='Career']
        
        df2 = pd.DataFrame()
        if not playoffs1.empty:
            df2 = playoffs1[playoffs1['Season']=='Career']
        
        comp_df1 = create_comp_df(df1, df2)

        # player 2 stuff
        p2_obj, reg2, playoffs2, p2_info = p2_recv
        df1 = reg2[reg2['Season']=='Career']
        
        df2 = pd.DataFrame()
        if not playoffs2.empty:
            df2 = playoffs2[playoffs2['Season']=='Career']            
        
        comp_df2 = create_comp_df(df1, df2)

        score = get_similarity_score(p1_obj.id, p2_obj.id)

    return p1_info, p2_info, comp_df1, comp_df2, score

def handle_comp_dict(comp_df1: pd.DataFrame, comp_df2: pd.DataFrame) -> tuple[dict,dict]:
    if comp_df1 is None or comp_df2 is None:
         return {}, {}
    return create_comp_dict(comp_df1, comp_df2)

def handle_kmeans(id: int) -> tuple[int, list[dict]]:
    return get_kmeans_cluster(id)