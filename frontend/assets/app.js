const product = document.querySelector('#product');
const generate = document.querySelector('#generate');
const draftList = document.querySelector('#drafts');
const feedback = document.querySelector('#feedback');
const preview = document.querySelector('#product-preview');
const draftCount = document.querySelector('#draft-count');
let catalog = [];

async function api(path, method = 'GET', body) {
  const response = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : 'The request could not be completed.');
  }
  return data;
}

function element(tag, text = '', className = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function message(text, isError = false) {
  feedback.textContent = text;
  feedback.classList.toggle('error', isError);
}

function renderSource(facts, source) {
  const details = element('details');
  details.append(element('summary', 'Verified product facts'), element('p', facts));
  if (/^https?:\/\//i.test(source)) {
    const link = element('a', 'Official product page ↗');
    link.href = source;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    details.append(link);
  }
  return details;
}

function updateProduct() {
  const selected = catalog.find(item => item.id === product.value);
  preview.replaceChildren();
  preview.hidden = !selected;
  generate.disabled = !selected;
  if (selected) preview.append(renderSource(selected.facts, selected.source));
}

function updateDraftCount() {
  const count = draftList.querySelectorAll('article').length;
  draftCount.textContent = count === 1 ? '1 draft' : `${count} drafts`;
  draftCount.hidden = false;
}

function renderDraft(draft) {
  const article = element('article');
  const heading = element('div', '', 'draft-heading');
  const badge = element('span', draft.status, 'pill');
  badge.dataset.status = draft.status;
  heading.append(element('h3', draft.product), badge);

  const channels = element('div', '', 'channels');
  const instagram = element('section', '', 'channel');
  const visual = element('div', '', 'visual');
  visual.append(element('strong', 'Visual concept'), element('p', draft.visual));
  instagram.append(element('h4', 'Instagram'), element('p', draft.caption), visual);
  const email = element('section', '', 'channel');
  email.append(element('h4', 'Promotional email'), element('strong', draft.subject), element('p', draft.email));
  const ads = element('section', '', 'channel');
  const hooks = element('ol');
  for (const hook of [draft.hook_1, draft.hook_2, draft.hook_3]) hooks.append(element('li', hook));
  ads.append(element('h4', 'Ad hooks'), hooks);
  channels.append(instagram, email, ads);

  const actions = element('div', '', 'actions');
  for (const [label, status] of [['Approve', 'Approved'], ['Request changes', 'Changes requested']]) {
    const button = element('button', label, status === 'Approved' ? 'primary' : '');
    button.type = 'button';
    button.disabled = draft.status === status;
    button.addEventListener('click', async () => {
      for (const action of actions.children) action.disabled = true;
      try {
        const result = await api('/api/drafts/' + draft.id, 'PATCH', { status });
        const updated = renderDraft({ ...draft, status: result.status });
        article.replaceWith(updated);
        updated.querySelector('.actions button:enabled')?.focus();
        message('Review status saved.');
      } catch (error) {
        message(error.message, true);
        for (const action of actions.children) action.disabled = action.dataset.status === draft.status;
      }
    });
    button.dataset.status = status;
    actions.append(button);
  }
  article.append(heading, renderSource(draft.facts, draft.source), channels, actions);
  return article;
}

async function loadPage() {
  try {
    const [products, drafts] = await Promise.all([api('/api/products'), api('/api/drafts')]);
    catalog = products;
    product.replaceChildren(new Option('Choose a product', ''));
    for (const item of products) product.add(new Option(item.name, item.id));
    product.disabled = products.length === 0;
    updateProduct();
    draftList.replaceChildren(...(drafts.length
      ? drafts.map(renderDraft)
      : [element('p', 'No drafts yet. Choose a product to generate your first draft.', 'empty')]));
    updateDraftCount();
    if (!products.length) message('Add at least one product to the Products tab.');
  } catch (error) {
    product.replaceChildren(new Option('Products unavailable', ''));
    draftList.replaceChildren(element('p', 'Drafts are unavailable. Reload after checking the connection.', 'empty'));
    message(error.message, true);
  }
}

product.addEventListener('change', updateProduct);

document.querySelector('#generator').addEventListener('submit', async (event) => {
  event.preventDefault();
  generate.disabled = true;
  product.disabled = true;
  generate.textContent = 'Generating…';
  message('Generating and checking your drafts…');
  try {
    const draft = await api('/api/drafts', 'POST', { product_id: product.value });
    draftList.querySelector('.empty')?.remove();
    draftList.prepend(renderDraft(draft));
    updateDraftCount();
    message('Draft saved to Google Sheets and ready for review.');
  } catch (error) {
    message(error.message, true);
  } finally {
    product.disabled = false;
    generate.disabled = !product.value;
    generate.textContent = 'Generate content';
  }
});

loadPage();
