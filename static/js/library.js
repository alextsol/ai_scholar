/**
 * Library actions: save a paper, export search results, remove a saved paper.
 * CSRF tokens are added to every POST by the fetch wrapper in base.js.
 */
(function () {
    function readPaper(card) {
        try {
            return JSON.parse(card.dataset.paper);
        } catch (e) {
            return null;
        }
    }

    async function savePaper(button) {
        const paper = readPaper(button.closest('.result-card'));
        if (!paper) return;
        button.disabled = true;
        try {
            const response = await fetch('/library/save', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(paper)
            });
            const data = await response.json();
            if (!response.ok || !data.success) throw new Error(data.error || 'Save failed');
            button.innerHTML = '<i class="fas fa-bookmark me-1"></i>Saved';
            button.classList.replace('btn-outline-primary', 'btn-primary');
        } catch (error) {
            button.disabled = false;
            window.aiScholar?.showNotification(error.message, 'error');
        }
    }

    async function exportResults(button) {
        const papers = [...document.querySelectorAll('.result-card[data-paper]')]
            .map(readPaper).filter(Boolean);
        if (!papers.length) return;
        const format = button.dataset.format;
        try {
            const response = await fetch(`/export/${format}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ papers })
            });
            if (!response.ok) throw new Error('Export failed');
            const url = URL.createObjectURL(await response.blob());
            const link = document.createElement('a');
            link.href = url;
            link.download = `ai_scholar_results.${format === 'bibtex' ? 'bib' : 'csv'}`;
            link.click();
            URL.revokeObjectURL(url);
        } catch (error) {
            window.aiScholar?.showNotification(error.message, 'error');
        }
    }

    async function deleteSaved(button) {
        const response = await fetch(`/library/delete/${button.dataset.paperId}`, { method: 'POST' });
        if (response.ok) {
            button.closest('.saved-paper')?.remove();
            if (!document.querySelector('.saved-paper')) window.location.reload();
        }
    }

    document.addEventListener('click', (event) => {
        const save = event.target.closest('.save-paper-btn');
        const exp = event.target.closest('.export-results-btn');
        const del = event.target.closest('.delete-saved-btn');
        if (save) savePaper(save);
        else if (exp) exportResults(exp);
        else if (del) deleteSaved(del);
    });
})();
