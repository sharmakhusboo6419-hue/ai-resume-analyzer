const $ = id => document.getElementById(id);
const MAX_BYTES = 4 * 1024 * 1024;
let checked = null; // the latest checked resume: { text, role, missing }
let reviewText = '';

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function send(url, options) {
  let response;
  try {
    response = await fetch(url, { method: 'POST', ...options });
  } catch {
    throw new Error('Could not reach the server. Check your internet connection and try again.');
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || 'Something went wrong. Please try again.');
  return data;
}

const sendJson = (url, body) =>
  send(url, { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

// Shows Gemini's simple Markdown (headings, lists, bold). Everything is added as plain
// text, so nothing in a resume or an AI answer can run as code on the page.
function showMarkdown(box, markdown) {
  box.replaceChildren();
  let list = null;
  const addInline = (parent, text) => {
    const styled = /\*\*(.+?)\*\*|\*([^\s*](?:[^*]*[^\s*])?)\*|`([^`]+)`/g;
    let position = 0;
    for (const match of text.matchAll(styled)) {
      parent.append(text.slice(position, match.index));
      const [, bold, italic, code] = match;
      if (bold) parent.append(addInline(element('strong'), bold));
      else if (italic) parent.append(element('em', italic));
      else parent.append(code);
      position = match.index + match[0].length;
    }
    parent.append(text.slice(position));
    return parent;
  };
  for (const line of markdown.split('\n')) {
    const heading = /^#{1,6}\s+(.*)/.exec(line);
    const item = /^\s*(?:([-*•])|\d+[.)])\s+(.*)/.exec(line);
    if (item) {
      const tag = item[1] ? 'UL' : 'OL';
      const content = addInline(element('li'), item[2]);
      if (list && /^\s{2,}/.test(line)) { // an indented item goes inside the item above it
        const parent = list.lastChild;
        if (parent.lastChild?.tagName !== tag) parent.append(element(tag));
        parent.lastChild.append(content);
        continue;
      }
      if (list?.tagName !== tag) box.append(list = element(tag));
      list.append(content);
    } else if (line.trim()) {
      if (!heading && list && /^\s/.test(line)) {
        addInline(list.lastChild, ` ${line.trim()}`);
        continue;
      }
      list = null;
      box.append(addInline(element(heading ? 'h3' : 'p'), heading ? heading[1].replaceAll('**', '') : line.trim()));
    }
  }
}

function showScore(data) {
  $('sheetLabel').textContent = 'Your resume';
  $('sheet').replaceChildren(...data.pieces.map(([text, kind]) => kind ? element('mark', text, kind) : text));
  $('sheet').scrollTop = 0;
  $('total').textContent = Math.round(data.total);
  $('areas').replaceChildren(...['Keywords', 'Experience', 'Education', 'Structure'].map(name => {
    const value = Math.round(data.scores[name]);
    const row = element('div', undefined, 'area');
    const label = element('p');
    label.append(element('strong', name), element('span', `${value} / 100`));
    const bar = element('progress');
    bar.max = 100;
    bar.value = value;
    bar.setAttribute('aria-label', name);
    row.append(label, bar);
    return row;
  }));
  const tips = data.tips.length ? data.tips : ['All the basic checks passed.'];
  $('tips').replaceChildren(...tips.map(tip => element('li', tip)));
  $('results').hidden = false;
  $('scoreHeading').focus({ preventScroll: true });
  $('results').scrollIntoView();
}

async function loadReview() {
  const resume = checked;
  reviewText = '';
  $('retry').hidden = $('download').hidden = true;
  $('review').replaceChildren(element('p', 'Gemini is reading your resume. This can take up to a minute.'));
  try {
    const { answer } = await sendJson('/api/review', resume);
    if (resume !== checked) return; // a newer resume was checked meanwhile
    reviewText = answer;
    showMarkdown($('review'), answer);
    $('download').hidden = false;
  } catch (error) {
    if (resume !== checked) return;
    $('review').replaceChildren(element('p', error.message));
    $('retry').hidden = false;
  }
}

// Runs a form's work with its button switched off, and shows any problem under it.
function onSubmit(form, errorBox, busyText, work) {
  const button = form.querySelector('button[type=submit]');
  const label = button.textContent;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    errorBox.textContent = '';
    button.disabled = true;
    button.textContent = busyText;
    try {
      await work();
    } catch (error) {
      errorBox.textContent = error.message;
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  });
}

onSubmit($('checkForm'), $('checkError'), 'Checking...', async () => {
  const role = $('role').value.trim();
  const file = $('resume').files[0];
  if (!role || !file || !$('keywords').value.trim()) {
    throw new Error('Please fill in the job, choose your resume and add at least one keyword.');
  }
  if (file.size > MAX_BYTES) throw new Error('That file is too big. The limit is 4 MB.');
  const data = await send('/api/score', { body: new FormData($('checkForm')) });
  checked = { text: data.text, role, missing: data.missing.join(', ') };
  showScore(data);
  if (!$('bulletRole').value) $('bulletRole').value = role;
  loadReview(); // the score is already on screen while this runs
});

onSubmit($('rewriteForm'), $('rewriteError'), 'Rewriting...', async () => {
  const role = $('bulletRole').value.trim();
  const bullet = $('bullet').value.trim();
  $('rewriteAnswer').replaceChildren();
  if (!role || !bullet) throw new Error('Please fill in both the job and the bullet point.');
  const { answer } = await sendJson('/api/rewrite', { role, bullet });
  showMarkdown($('rewriteAnswer'), answer);
});

$('retry').addEventListener('click', loadReview);
$('download').addEventListener('click', () => {
  const link = element('a');
  link.href = URL.createObjectURL(new Blob([reviewText], { type: 'text/markdown' }));
  link.download = 'resume-review.md';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
