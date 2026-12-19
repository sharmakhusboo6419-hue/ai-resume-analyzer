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

// Sends one line of the resume to the rewrite box below.
function rewriteLine(line) {
  $('bullet').value = line.replace(/^[\s•●▪◦‣*\-–]+/, '').trim();
  if (!$('bulletRole').value) $('bulletRole').value = checked?.role || '';
  $('rewriteAnswer').replaceChildren();
  $('rewrite').scrollIntoView();
  $('bullet').focus({ preventScroll: true });
}

// Presentational only: names the colour band for a 0-100 score.
const band = score => (score >= 75 ? 'good' : score >= 50 ? 'fair' : 'low');

// Presentational only: shows the bottom fade and "Scroll to read more" while the sheet has more text below.
function updateSheetCue() {
  const sheet = $('sheet');
  const more = sheet.scrollHeight - sheet.clientHeight - sheet.scrollTop > 4;
  sheet.parentElement.classList.toggle('has-more', more);
}
$('sheet').addEventListener('scroll', updateSheetCue, { passive: true });
window.addEventListener('resize', updateSheetCue);
updateSheetCue();

function showScore(data) {
  $('sheetLabel').textContent = 'Your resume';
  let offset = 0;
  $('sheet').replaceChildren(...data.pieces.map(([text, kind]) => {
    const start = offset;
    offset += text.length;
    if (kind !== 'weak') return kind ? element('mark', text, kind) : text;
    // A weak phrase is a button: it sends its whole line to the rewrite box.
    const button = element('button', text, 'weak');
    button.type = 'button';
    button.title = 'Rewrite this line';
    const lineStart = data.text.lastIndexOf('\n', start) + 1;
    const lineEnd = data.text.indexOf('\n', start);
    const line = data.text.slice(lineStart, lineEnd === -1 ? undefined : lineEnd);
    button.setAttribute('aria-label', `Rewrite: ${line.trim()}`);
    button.addEventListener('click', () => rewriteLine(line));
    const mark = element('mark', undefined, 'weak');
    mark.append(button);
    return mark;
  }));
  $('sheet').scrollTop = 0;
  updateSheetCue();
  const total = Math.round(data.total);
  $('total').textContent = total;
  const gauge = $('total').closest('.gauge');
  gauge.style.setProperty('--score', total);
  gauge.dataset.band = band(total);
  $('areas').replaceChildren(...['Keywords', 'Experience', 'Education', 'Structure'].map(name => {
    const value = Math.round(data.scores[name]);
    const row = element('div', undefined, 'area');
    row.dataset.band = band(value);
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

// Picks the skills out of a pasted job advert and adds them to the keyword box.
async function findKeywords() {
  const advert = $('advert').value.trim();
  if (!advert) throw new Error('Paste the job advert first.');
  const { keywords } = await sendJson('/api/keywords', { advert });
  if (!keywords.length) {
    $('advertHint').textContent = 'No common skills were found in the advert. Type the keywords below instead.';
    return;
  }
  const current = $('keywords').value.split(/[,\n]/).map(word => word.trim()).filter(Boolean);
  const known = new Set(current.map(word => word.toLowerCase()));
  const added = keywords.filter(word => !known.has(word.toLowerCase()));
  $('keywords').value = [...current, ...added].join(', ');
  $('advertHint').textContent = added.length
    ? `Added ${added.length} keyword${added.length > 1 ? 's' : ''}. Remove any that do not fit the job.`
    : 'Those keywords are already in the box.';
}

$('findKeywords').addEventListener('click', async () => {
  const button = $('findKeywords');
  button.disabled = true;
  $('advertHint').textContent = '';
  try {
    await findKeywords();
  } catch (error) {
    $('advertHint').textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

onSubmit($('checkForm'), $('checkError'), 'Checking...', async () => {
  const role = $('role').value.trim();
  const file = $('resume').files[0];
  // With an advert but no keywords, pick them out of the advert first.
  if (!$('keywords').value.trim() && $('advert').value.trim()) await findKeywords();
  if (!role || !file || !$('keywords').value.trim()) {
    throw new Error('Please fill in the job, choose your resume and add keywords or paste the job advert.');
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

// A resume made in the builder arrives here as a Word file, ready to check.
(function useBuiltResume() {
  let built;
  try {
    built = JSON.parse(sessionStorage.getItem('builtResume'));
    sessionStorage.removeItem('builtResume');
  } catch {
    return;
  }
  if (!built?.data) return;
  try {
    const bytes = Uint8Array.from(atob(built.data.split(',')[1]), char => char.charCodeAt(0));
    const files = new DataTransfer();
    files.items.add(new File([bytes], built.name, {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    }));
    $('resume').files = files.files;
  } catch {
    return; // an older browser: the person can still upload the downloaded file
  }
  if (built.role && !$('role').value) $('role').value = built.role;
  $('resumeHint').textContent = `Using the resume you built (${built.name}). Now add keywords or paste the job advert, then check it.`;
  $('advert').focus();
})();
