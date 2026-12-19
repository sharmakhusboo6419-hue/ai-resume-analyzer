// The resume builder: a form, a live preview, PDF and Word downloads, and a hand-off to the checker.
// Everything typed is added to the page as plain text, so nothing typed can run as code.
const $ = id => document.getElementById(id);
const STORE = 'resumeBuilder.v1';
const SECTIONS = ['experience', 'projects', 'education'];
const LABELS = { experience: 'Experience', projects: 'Project', education: 'Education' };
let uid = 0;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const lines = text => (text || '').split('\n').map(line => line.replace(/^[\s•●▪◦‣*\-–]+/, '').trim()).filter(Boolean);
const skills = text => (text || '').split(/[,\n]/).map(word => word.trim()).filter(Boolean);

// ----- Reading and saving the form -----

function collect() {
  const data = {};
  for (const input of $('buildForm').querySelectorAll('[data-key]')) {
    if (!input.closest('.entry')) data[input.dataset.key] = input.value;
  }
  for (const section of SECTIONS) {
    data[section] = [...$(`${section}List`).children].map(entry => {
      const item = {};
      for (const input of entry.querySelectorAll('[data-key]')) item[input.dataset.key] = input.value;
      return item;
    });
  }
  return data;
}

function save() {
  try {
    localStorage.setItem(STORE, JSON.stringify(collect()));
  } catch { /* private browsing or storage full: the builder still works, it just won't remember */ }
}

function load() {
  try {
    return JSON.parse(localStorage.getItem(STORE)) || null;
  } catch {
    return null;
  }
}

// ----- Repeatable entries -----

function numberEntries(section) {
  [...$(`${section}List`).children].forEach((entry, index) => {
    const title = `${LABELS[section]} ${index + 1}`;
    entry.querySelector('.entry-title').textContent = title;
    entry.querySelector('.remove').setAttribute('aria-label', `Remove ${title.toLowerCase()}`);
  });
}

function addEntry(section, values = {}, focus = false) {
  const entry = $(`tpl-${section}`).content.firstElementChild.cloneNode(true);
  // Templates cannot hold unique ids, so each label is tied to its field here.
  for (const label of entry.querySelectorAll('label')) {
    const field = label.nextElementSibling;
    if (field?.matches('input, textarea')) {
      field.id = `f${++uid}`;
      label.htmlFor = field.id;
    }
  }
  for (const input of entry.querySelectorAll('[data-key]')) input.value = values[input.dataset.key] || '';
  entry.querySelector('.remove').addEventListener('click', () => {
    const list = entry.parentElement;
    entry.remove();
    numberEntries(section);
    (list.lastElementChild?.querySelector('input') || list.nextElementSibling).focus();
    update();
  });
  $(`${section}List`).append(entry);
  numberEntries(section);
  if (focus) entry.querySelector('input').focus();
  return entry;
}

function fill(data) {
  for (const input of $('buildForm').querySelectorAll('[data-key]')) {
    if (!input.closest('.entry')) input.value = data?.[input.dataset.key] || '';
  }
  for (const section of SECTIONS) {
    $(`${section}List`).replaceChildren();
    const items = data?.[section]?.length ? data[section] : [{}];
    items.forEach(item => addEntry(section, item));
  }
}

// ----- The preview -----

function heading(title) {
  return element('h2', title);
}

function entryLine(title, detail, dates) {
  const row = element('div', undefined, 'cv-entry');
  const left = element('p');
  if (title) left.append(element('strong', title));
  if (detail) left.append(title ? `, ${detail}` : detail);
  row.append(left);
  if (dates) row.append(element('span', dates, 'cv-dates'));
  return row;
}

function bulletList(text) {
  const items = lines(text);
  if (!items.length) return [];
  const list = element('ul');
  // The bullet is real text, not a list marker, so it survives in the PDF for hiring software to read.
  list.append(...items.map(item => element('li', `• ${item}`)));
  return [list];
}

const hasAny = item => Object.values(item).some(value => value.trim());

function render(data) {
  const paper = $('preview');
  const parts = [];
  const name = data.name.trim();
  parts.push(element('h1', name || 'Your name', name ? '' : 'cv-placeholder'));
  const contact = [data.email, data.phone, data.location, data.links].map(part => part.trim()).filter(Boolean);
  parts.push(element('p', contact.length ? contact.join('  |  ') : 'email  |  phone  |  city', `cv-contact${contact.length ? '' : ' cv-placeholder'}`));

  if (data.summary.trim()) parts.push(heading('Summary'), element('p', data.summary.trim()));

  const jobs = data.experience.filter(hasAny);
  if (jobs.length) {
    parts.push(heading('Experience'));
    for (const job of jobs) parts.push(entryLine(job.role.trim(), job.org.trim(), job.dates.trim()), ...bulletList(job.bullets));
  }
  const projects = data.projects.filter(hasAny);
  if (projects.length) {
    parts.push(heading('Projects'));
    for (const project of projects) {
      const detail = [project.tech, project.link].map(part => part.trim()).filter(Boolean).join(' | ');
      parts.push(entryLine(project.name.trim(), '', detail), ...bulletList(project.bullets));
    }
  }
  const courses = data.education.filter(hasAny);
  if (courses.length) {
    parts.push(heading('Education'));
    for (const course of courses) {
      parts.push(entryLine(course.degree.trim(), course.school.trim(), course.dates.trim()));
      if (course.score.trim()) parts.push(element('p', course.score.trim(), 'cv-score'));
    }
  }
  if (skills(data.skills).length) parts.push(heading('Skills'), element('p', skills(data.skills).join(', ')));
  if (lines(data.extras).length) parts.push(heading('Certifications and achievements'), ...bulletList(data.extras));

  if (parts.length === 2) {
    parts.push(element('p', 'Start filling in the form and your resume appears here.', 'cv-placeholder cv-empty'));
  }
  paper.replaceChildren(...parts);
}

let saveTimer;
function update() {
  render(collect());
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, 300);
}

// ----- Buttons -----

function status(message, isError = false) {
  $('buildStatus').textContent = message;
  $('buildStatus').classList.toggle('error', isError);
}

function needName() {
  if ($('b-name').value.trim()) return false;
  status('Please add your name first.', true);
  $('b-name').focus();
  return true;
}

async function wordFile() {
  let response;
  try {
    response = await fetch('/api/docx', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(collect()),
    });
  } catch {
    throw new Error('Could not reach the server. Check your internet connection and try again.');
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || 'Something went wrong. Please try again.');
  }
  const name = /filename="?([^";]+)"?/.exec(response.headers.get('Content-Disposition') || '')?.[1] || 'resume.docx';
  return { blob: await response.blob(), name };
}

// Runs a button's work with it switched off, and shows any problem in the status line.
function onClick(button, busyText, work) {
  const label = button.textContent;
  button.addEventListener('click', async () => {
    if (needName()) return;
    status('');
    button.disabled = true;
    button.textContent = busyText;
    try {
      await work();
    } catch (error) {
      status(error.message, true);
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  });
}

$('downloadPdf').addEventListener('click', () => {
  if (needName()) return;
  status('In the print window, choose “Save as PDF” as the printer.');
  // The browser names the PDF after the page title.
  const title = document.title;
  document.title = `${$('b-name').value.trim()} - Resume`;
  window.print();
  document.title = title;
});

onClick($('downloadWord'), 'Preparing...', async () => {
  const { blob, name } = await wordFile();
  const link = element('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  status(`Downloaded ${name}.`);
});

// Hands the Word file to the checker on the main page, which reads .docx files.
onClick($('checkBuilt'), 'Opening...', async () => {
  const { blob, name } = await wordFile();
  const data = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('Could not prepare your resume. Please try again.'));
    reader.readAsDataURL(blob);
  });
  try {
    sessionStorage.setItem('builtResume', JSON.stringify({ name, data, role: $('b-role').value.trim() }));
  } catch {
    throw new Error('Your browser blocked passing the resume to the checker. Download the Word file and upload it there instead.');
  }
  window.location.href = '/#check';
});

$('clearAll').addEventListener('click', () => {
  if (!window.confirm('Clear the whole form and start again? This cannot be undone.')) return;
  try { localStorage.removeItem(STORE); } catch { /* nothing saved */ }
  fill(null);
  update();
  status('The form has been cleared.');
  $('b-name').focus();
});

for (const button of document.querySelectorAll('[data-add]')) {
  button.addEventListener('click', () => {
    addEntry(button.dataset.add, {}, true);
    update();
  });
}

$('buildForm').addEventListener('input', update);
fill(load());
render(collect());
