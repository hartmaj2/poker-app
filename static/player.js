import {$, $$, api, Connection, escapeHTML as esc, number as n} from './common.js';

let state, data, busy = false, wager = '', wagerRevision, wakeLock;
let replaceWagerOnDigit = false;
let startingStackEdited = false;
let dealerKey, dealerPreview, dealerWinners, dealerReadyAt = 0;
const dealerDialog = $('#dealer-dialog');
const rankingsDialog = $('#rankings-dialog');
const joinScreen = $('#join-screen'), scoreboard = $('#scoreboard'), wagerDialog = $('#wager-dialog');
const connection = new Connection({onState: render, onConnection: connected => {
  $('#connection-warning').hidden = connected;
  updateButtons();
}});
$('#connection-warning').hidden = false;
$('#starting-stack').addEventListener('input', () => { startingStackEdited = true; });

function scoreAmount(value) {
  return n(Number.isSafeInteger(value) && value >= 0 ? value : 0);
}

function render(next) {
  data = next;
  state = next.player;
  joinScreen.hidden = !!state;
  scoreboard.hidden = !state;
  if (!state) {
    if (rankingsDialog.open) rankingsDialog.close();
    if (wagerDialog.open) wagerDialog.close();
    renderDealer();
    const ready = next.created && !next.ended && !next.recovery_required;
    $('#join-button').disabled = !ready || busy;
    $('#join-message').textContent = next.recovery_required ? 'Waiting for the host to resume.' : !next.created ? 'Waiting for the host to open the table.' : next.ended ? 'The game has ended.' : '';
    $('#join-stack-field').hidden = !next.config?.individual_stacks;
    $('#starting-stack').required = !!next.config?.individual_stacks;
    if (!startingStackEdited) $('#starting-stack').value = next.config?.starting_stack || 1000;
    return;
  }
  $('#player-name').textContent = state.name;
  $('#badges').innerHTML = state.badges.map(b => `<span class="position-badge">${esc(b)}</span>`).join('');
  $('#stack-amount').textContent = scoreAmount(state.stack);
  $('#bet-amount').textContent = scoreAmount(state.bet);
  $('#committed-amount').textContent = scoreAmount(state.contribution);
  const turn = !!Object.keys(state.actions).length;
  scoreboard.classList.toggle('is-turn', turn);
  scoreboard.classList.toggle('is-folded', state.folded && state.phase !== 'complete');
  $('#player-status').textContent = state.status.toUpperCase();
  $('#player-status').classList.toggle('turn-status', turn);
  const actions = state.actions;
  const buttons = [];
  if (turn) {
    buttons.push('<button class="fold" data-action="fold">FOLD</button>');
    if (actions.check) buttons.push('<button class="positive" data-action="check">CHECK</button>');
    else buttons.push(`<button class="positive" data-action="call">CALL ${n(actions.call)}</button>`);
    if (actions.wager) buttons.push(`<button class="raise" data-action="${actions.wager}">${actions.wager.toUpperCase()}</button>`);
    if (actions.all_in) buttons.push('<button class="all-in" data-action="all_in">ALL-IN</button>');
  }
  $('#player-actions').innerHTML = buttons.join('');
  renderDealer();
  updateButtons();
  fitNumbers();
  if (wagerDialog.open && (wagerRevision !== next.revision || !turn)) wagerDialog.close();
}

function fitNumbers() {
  for (const selector of ['#stack-amount', '#bet-amount']) {
    const el = $(selector);
    el.style.fontSize = '';
    let size = parseFloat(getComputedStyle(el).fontSize);
    const minimum = 22;
    while (el.scrollWidth > el.clientWidth && size > minimum) {
      size = Math.max(minimum, size - 1);
      el.style.fontSize = `${size}px`;
    }
  }
}
window.addEventListener('resize', fitNumbers);

function updateButtons() {
  $$('#player-actions button, #dealer-open, #dealer-confirm, #dealer-back, #dealer-content input').forEach(button => button.disabled = busy || !connection?.online || button.dataset.automatic === 'true');
  $('#dealer-confirm').disabled ||= Date.now() < dealerReadyAt;
  $('#dealer-connection').hidden = !!connection?.online;
  if (wagerDialog.open) updateWager();
}
function error(message) {
  $('#player-error').textContent = message;
  $('#player-error').hidden = !message;
  $('#dealer-error').textContent = message;
  $('#dealer-error').hidden = !message;
}
async function submit(action, amount, confirmed = false) {
  if (busy) return;
  busy = true;
  error('');
  updateButtons();
  try { await connection.command('act', {action, ...(amount === undefined ? {} : {amount}), confirmed}); }
  catch (err) { error(err.message); }
  finally { busy = false; updateButtons(); }
}

$('#join-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (busy) return;
  busy = true;
  $('#join-button').disabled = true;
  try {
    const joined = await api('/api/join', {name: $('#nickname').value.trim(), stack: Number($('#starting-stack').value)});
    connection.receive(joined);
    connection.reconnect();
    requestWakeLock();
  } catch (err) { $('#join-message').textContent = err.message; }
  finally { busy = false; $('#join-button').disabled = !data?.created || data.ended || data.recovery_required; }
});

$('#player-actions').addEventListener('click', async event => {
  const action = event.target.closest('button')?.dataset.action;
  if (!action || busy) return;
  requestWakeLock();
  if (['bet', 'raise'].includes(action)) {
    wagerRevision = data.revision;
    wager = String(state.actions.minimum);
    replaceWagerOnDigit = true;
    $('#wager-title').textContent = action === 'raise' ? 'RAISE TO' : 'BET TOTAL';
    updateWager();
    wagerDialog.showModal();
  } else if (action === 'all_in' || (action === 'call' && state.actions.call === state.stack)) {
    const revision = data.revision;
    if (await confirmAllIn(state.stack) && revision === data.revision && connection.online) await submit(action, undefined, true);
  } else await submit(action);
});

function confirmAllIn(amount) {
  const dialog = $('#confirm-dialog');
  $('#confirm-text').textContent = `Commit your remaining ${n(amount)} chips?`;
  dialog.showModal();
  return new Promise(resolve => {
    let agreed = false;
    $('#confirm-yes').onclick = () => { agreed = true; dialog.close(); };
    $('#confirm-cancel').onclick = () => dialog.close();
    dialog.addEventListener('close', () => resolve(agreed), {once: true});
  });
}
function updateWager() {
  if (!state?.actions?.maximum) return;
  const amount = Number(wager || 0), legal = state.actions;
  const valid = Number.isSafeInteger(amount) && amount > state.bet && amount <= legal.maximum && (amount >= legal.minimum || amount === legal.maximum);
  $('#wager-amount').value = n(amount);
  $('#wager-limits').textContent = `MIN ${n(legal.minimum)} · MAX ${n(legal.maximum)} · TOTAL BET`;
  $('#wager-add').textContent = n(Math.max(0, amount - state.bet));
  $('#wager-after').textContent = n(Math.max(0, state.stack - Math.max(0, amount - state.bet)));
  $('#wager-confirm').disabled = !valid || busy || !connection.online || wagerRevision !== data.revision;
  $('#wager-confirm').textContent = `${legal.wager === 'raise' ? 'RAISE TO' : 'BET'} ${n(amount)}`;
}
$('#keypad').addEventListener('click', event => {
  const key = event.target.closest('button')?.dataset.key;
  if (key === undefined) return;
  if (key === 'clear') wager = '';
  else if (key === 'back') wager = wager.slice(0, -1);
  else {
    if (replaceWagerOnDigit) wager = '';
    if (wager.length < String(state.actions.maximum).length) wager = (wager === '0' ? '' : wager) + key;
  }
  replaceWagerOnDigit = false;
  updateWager();
});
$('#wager-min').onclick = () => { wager = String(state.actions.minimum); replaceWagerOnDigit = true; updateWager(); };
$('#wager-max').onclick = () => { wager = String(state.actions.maximum); replaceWagerOnDigit = true; updateWager(); };
$('#wager-confirm').onclick = async () => {
  const amount = Number(wager), revision = wagerRevision, action = state.actions.wager;
  if ($('#wager-confirm').disabled) return;
  if (amount === state.actions.maximum && !await confirmAllIn(amount - state.bet)) return;
  if (revision !== data.revision || !connection.online) return;
  wagerDialog.close();
  await submit(action, amount, amount === state.actions.maximum);
};

async function requestWakeLock() {
  if (wakeLock && !wakeLock.released) return;
  if (!('wakeLock' in navigator) || !window.isSecureContext) return;
  try {
    wakeLock = await navigator.wakeLock.request('screen');
  } catch {
    // Browser and power-saving restrictions can prevent a wake lock.
  }
}
$('#hand-rankings').onclick = () => rankingsDialog.showModal();
$('#rankings-close').onclick = () => rankingsDialog.close();
rankingsDialog.addEventListener('close', () => {
  if (!scoreboard.hidden) $('#hand-rankings').focus({preventScroll: true});
});
rankingsDialog.addEventListener('click', event => {
  if (event.target !== rankingsDialog) return;
  const rect = rankingsDialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) rankingsDialog.close();
});
document.addEventListener('visibilitychange', () => { if (!document.hidden && state) requestWakeLock(); });

async function initialize() {
  const recovery = new URLSearchParams(location.hash.slice(1)).get('recover');
  if (recovery) {
    history.replaceState(null, '', location.pathname);
    try { connection.receive(await api('/api/recover', {token: recovery})); connection.reconnect(); }
    catch (err) { $('#join-message').textContent = err.message; alert(err.message); }
  }
  await connection.sync().catch(err => { joinScreen.hidden = false; $('#join-message').textContent = err.message; });
  if (state) requestWakeLock();
}
initialize();


// Dealer instructions are transient: the stack stays the main phone screen.
function delayDealerConfirm() {
  dealerReadyAt = Date.now() + 500;
  setTimeout(updateButtons, 510);
}
function renderDealer() {
  const task = state?.dealer_task;
  $('#dealer-open').hidden = !task;
  if (!task) {
    if (dealerDialog.open) dealerDialog.close();
    dealerKey = null; dealerPreview = null;
    return;
  }
  const key = `${state.hand_number}:${task.kind}:${task.stage || ''}`;
  const changed = key !== dealerKey;
  if (changed || (dealerPreview && dealerPreview.revision !== data.revision)) dealerPreview = null;
  const checked = changed ? new Set() : new Set(dealerWinners && !$('#dealer-content input') ? Object.entries(dealerWinners).flatMap(([pot, ids]) => ids.map(id => `${pot}:${id}`)) : $$('#dealer-content input:checked').map(el => `${el.dataset.pot}:${el.value}`));
  if (changed) { dealerWinners = null; delayDealerConfirm(); }
  dealerKey = key;
  $('#dealer-title').textContent = task.title;
  $('#dealer-detail').textContent = task.detail;
  $('#dealer-open').textContent = task.kind === 'start' ? 'DEALER · START HAND' : task.kind === 'deal' ? `DEALER · ${task.title.toUpperCase()}` : 'DEALER · SELECT WINNERS';
  $('#dealer-back').hidden = !dealerPreview;
  if (task.kind === 'showdown') {
    const name = id => task.players.find(p => p.id === id)?.name || '—';
    if (dealerPreview) {
      $('#dealer-title').textContent = 'Confirm payouts';
      $('#dealer-detail').textContent = 'Check the awards with the table before confirming.';
      $('#dealer-content').innerHTML = dealerPreview.pots.map((pot, index) => `<section class="dealer-pot"><h3>${index ? `SIDE POT ${index}` : 'MAIN POT'} · ${n(pot.amount)}</h3>${Object.entries(pot.awards).map(([id, amount]) => `<div class="dealer-award"><span>${esc(name(id))}</span><strong>+${n(amount)}</strong></div>`).join('')}</section>`).join('') + (dealerPreview.pots.length > 1 ? `<section class="dealer-pot"><h3>TOTAL RECEIVED</h3>${Object.entries(dealerPreview.awards).map(([id, amount]) => `<div class="dealer-award"><span>${esc(name(id))}</span><strong>+${n(amount)}</strong></div>`).join('')}</section>` : '');
    } else {
      $('#dealer-content').innerHTML = task.pots.map((pot, index) => `<fieldset class="dealer-pot"><legend>${index ? `SIDE POT ${index}` : 'MAIN POT'} · ${n(pot.amount)}</legend>${pot.eligible.map(id => `<label class="dealer-winner"><input type="checkbox" data-pot="${index}" value="${id}" ${pot.eligible.length === 1 || checked.has(`${index}:${id}`) ? 'checked' : ''} data-automatic="${pot.eligible.length === 1}"><span>${esc(name(id))}</span>${pot.eligible.length === 1 ? '<small>AUTO</small>' : ''}</label>`).join('')}</fieldset>`).join('');
    }
  } else {
    $('#dealer-content').textContent = task.summary?.join(' · ') || '';
  }
  $('#dealer-confirm').textContent = task.kind === 'start' ? 'START HAND' : task.kind === 'deal' ? 'CARDS DEALT' : dealerPreview ? 'CONFIRM PAYOUTS' : 'REVIEW PAYOUTS';
  if (changed) {
    error('');
    if (wagerDialog.open) wagerDialog.close();
    if (!dealerDialog.open) dealerDialog.showModal();
  }
  updateButtons();
}
$('#dealer-open').onclick = () => { error(''); dealerDialog.showModal(); requestWakeLock(); };
$('#dealer-close').onclick = () => dealerDialog.close();
$('#dealer-back').onclick = () => { dealerPreview = null; renderDealer(); };
$('#dealer-confirm').onclick = async () => {
  if (busy || !connection.online || !state?.dealer_task || Date.now() < dealerReadyAt) return;
  const task = state.dealer_task;
  busy = true; error(''); updateButtons();
  try {
    if (task.kind === 'showdown' && !dealerPreview) {
      dealerWinners = {};
      $$('#dealer-content input:checked').forEach(el => (dealerWinners[el.dataset.pot] ||= []).push(el.value));
      const revision = data.revision;
      const result = await api('/api/preview?host=false', {revision, winners:dealerWinners});
      if (revision !== data.revision || !state?.dealer_task) throw new Error('The table has changed. Select winners again.');
      dealerPreview = result;
      delayDealerConfirm();
      renderDealer();
    } else if (task.kind === 'showdown') {
      if (dealerPreview.revision !== data.revision) throw new Error('The table has changed. Review payouts again.');
      await connection.command('payout', {winners:dealerWinners, confirmed:true});
    } else {
      await connection.command(task.kind === 'start' ? 'start_hand' : 'confirm_deal');
    }
  } catch (err) { error(err.message); }
  finally { busy = false; updateButtons(); }
};
