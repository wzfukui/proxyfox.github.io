document.addEventListener('DOMContentLoaded', () => {
  const menuButton = document.querySelector('.menu-button');
  const nav = document.querySelector('.site-nav');

  const languages = document.querySelector('.language-picker');

  function closeMenu() {
    if (nav) nav.dataset.open = 'false';
    menuButton?.setAttribute('aria-expanded', 'false');
  }

  document.addEventListener('click', event => {
    if (languages && !languages.contains(event.target)) languages.open = false;
    if (!nav?.contains(event.target) && !menuButton?.contains(event.target)) closeMenu();
  });

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (languages?.open) {
      languages.open = false;
      languages.querySelector('summary').focus();
    } else if (nav?.dataset.open === 'true') {
      closeMenu();
      menuButton.focus();
    }
  });

  if (menuButton && nav) {
    menuButton.addEventListener('click', () => {
      const isOpen = nav.dataset.open === 'true';
      nav.dataset.open = String(!isOpen);
      menuButton.setAttribute('aria-expanded', String(!isOpen));
    });

    nav.querySelectorAll('a').forEach(link => {
      link.addEventListener('click', closeMenu);
    });
  }

  // Repeat translated headings on narrow screens without a second set of translations.
  document.querySelectorAll('.comparison-table').forEach(table => {
    const headings = table.tHead?.rows[0]?.cells;
    if (!headings || headings.length < 3) return;
    for (const row of table.tBodies[0].rows) {
      for (const cell of row.cells) {
        const label = document.createElement('span');
        label.className = 'column-label';
        label.setAttribute('aria-hidden', 'true');
        label.textContent = headings[cell.cellIndex].textContent;
        cell.prepend(label);
      }
    }
    table.classList.add('stackable');
  });

  document.querySelectorAll('.faq-question').forEach(button => {
    button.addEventListener('click', () => {
      const answer = document.getElementById(button.getAttribute('aria-controls'));
      const isOpen = button.getAttribute('aria-expanded') === 'true';
      button.setAttribute('aria-expanded', String(!isOpen));
      if (answer) answer.hidden = isOpen;
    });
  });
});
