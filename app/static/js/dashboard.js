import { api } from './api.js';

class Dashboard {
  constructor(table) {
    this.table = table;
    table.addEventListener('click', (event) => {
      const button = event.target.closest('[data-delete]');
      if (button) this.#remove(button);
    });
  }

  async #remove(button) {
    const row = button.closest('tr');
    const id = Number(button.dataset.delete);
    const name = button.dataset.name || 'this venue';

    if (!window.confirm(`Delete ${name}? This cannot be undone.`)) return;

    button.disabled = true;
    button.textContent = 'Deleting…';

    try {
      await api.deleteVenue(id);
      row.remove();
      if (!this.table.querySelector('tbody tr')) window.location.reload();
    } catch (error) {
      button.disabled = false;
      button.textContent = 'Delete';
      window.alert(error.message);
    }
  }
}

const table = document.querySelector('#venues');
if (table) new Dashboard(table);
