"""
Module for parsing raw HTML data and extracting relevant
awards information.
"""

import re
from bs4 import BeautifulSoup, Comment

def format_all_league(counter: dict) -> list:
    if counter is None:
        return
    format = []
    for category, count in counter.items():
        if 'Seeding' in category:
            continue # weird edge case for all-seeding teams
        if '1st' in category:
            team_name = "First Team"
        elif '2nd' in category:
            team_name = "Second Team"
        elif '3rd' in category:
            team_name = "Third Team"
        else:
            continue # this is for in season tournament teams

        # create the formatted string
        formatted_string = f"{count}x {category.replace(' (1st)', '').replace(' (2nd)', '').replace(' (3rd)', '')} {team_name}"
        format.append(formatted_string)
        
    return format

def seperate_all_league(soup: BeautifulSoup):
    # parses the HTML for all-league info (handles both current span layout and legacy td.single layout)

    if soup is None:
        return

    elements = soup.find_all('span')
    if not elements:
        elements = soup.find_all('td', class_='single')

    league_counts = {}
    for el in elements:
        text = el.get_text(' ', strip=True)

        if text:
            category = re.sub(r'^\d{4}-\d{2}\s*', '', text).strip()
            if not category:
                continue
            if category in league_counts:
                league_counts[category] += 1  # Increment count
            else:
                league_counts[category] = 1  # Initialize count

    return league_counts

def get_all_league_list(soup: BeautifulSoup) -> BeautifulSoup:
    # gets raw all-league data (Basketball-Reference wraps leaderboard divs inside HTML comments)
    if soup is None:
        return None

    div = soup.find('div', id='leaderboard_all_league')
    if div is not None:
        return div

    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        if 'leaderboard_all_league' in comment:
            comment_soup = BeautifulSoup(comment, 'html.parser')
            div = comment_soup.find('div', id='leaderboard_all_league')
            if div is not None:
                return div

    print("Div with id 'leaderboard_all_league' not found.")
    return None


def get_awards_list(soup: BeautifulSoup) -> list:
    ul = soup.find('ul', id="bling")

    if ul is None:
        return ["Awards N/A"]
    
    awards = []
    for li in ul.find_all('li'):
        award_text = li.get_text(strip=True) 
        if "All-" in award_text:
            continue # want to make distinctions between 1st/2nd/3rd teams
        elif "Sportsmanship" in award_text:
            continue

        awards.append(award_text)

    return awards

def get_priority_awards(awards: list[str]) -> dict:
    d = {"Rings": 0, "All-Star": 0, "All-NBA": 0}
    for award in awards:
        if "All Star" in award:
            d["All-Star"] = award.split('x')[0]
        elif "All-NBA" in award:
            d['All-NBA'] += int(award.split('x')[0])
        elif "NBA Champ" in award:
            if "x" not in award:
                d['Rings'] = 1
            else:
                d['Rings'] = award.split('x')[0]
    # print(d)
    return d