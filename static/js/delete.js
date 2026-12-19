document.addEventListener('DOMContentLoaded', () => {
    const updateButton = document.getElementById('delete-btn');

    if (updateButton) {
        updateButton.addEventListener('click', (event) => {
            const playerId = event.target.getAttribute('data-player-id');
            updatePlayer(playerId, updateButton);
        });
    }

    document.querySelectorAll('.last-updated[data-updated-at]').forEach((el) => {
        const iso = el.getAttribute('data-updated-at');
        if (!iso) return;
        const date = new Date(iso);
        if (Number.isNaN(date.getTime())) return;

        const formatted = new Intl.DateTimeFormat(undefined, {
            month: 'short',
            day: 'numeric',
            year: 'numeric',
            hour: 'numeric',
            minute: '2-digit',
        }).format(date);
        const timeEl = el.querySelector('.last-updated-time');
        if (timeEl) {
            timeEl.textContent = formatted;
        } else {
            el.textContent = `Last updated: ${formatted}`;
        }
        el.title = date.toUTCString();
    });
});

function updatePlayer(playerId, button) {
    const originalText = button.textContent;
    button.disabled = true;
    button.textContent = 'Updating...';

    fetch('/update_player', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({ player_id: playerId })
    })
    .then(async (response) => {
        const data = await response.json().catch(() => ({}));
        if (response.ok && data.success) {
            window.location.href = `/?reset=${encodeURIComponent(data.player_name)}`;
        } else {
            button.disabled = false;
            button.textContent = originalText;
            alert(data.error || 'Oops! There was an error updating the player. Try refreshing the page.');
        }
    })
    .catch(error => {
        console.error('Error:', error);
        button.disabled = false;
        button.textContent = originalText;
        alert('There was an error updating the player stats.');
    });
}
