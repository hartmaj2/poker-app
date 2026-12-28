import {$, $$, api, Connection, escapeHTML as esc, number as n} from './common.js';

let data, state, preview, selectedWinners, initializedSettings = false, busy = false;
let seatingOrder = [], seatingEdited = false, stackPlayer;
const phaseNames = {lobby: 'LOBBY', preflop: 'PRE-FLOP', flop: 'FLOP', turn: 'TURN', river: 'RIVER', showdown: 'SHOWDOWN', complete: 'HAND COMPLETE', ended: 'GAME ENDED'};
// Match administrative message formats, so a player named "Host" stays visible.
const administrativeHistory = [
  /^Host updated game settings$/,
  /^Host sets (?:next-hand )?blinds to [\d,]+ \/ [\d,]+$/,
  /^Host removes .+; cash-out [\d,]+$/,
  /^Host updates clockwise seating order$/,
  /^Host schedules clockwise seating order for next hand$/,
  /^Host cancels next-hand seating change$/,
  /^Host selects .+ as initial dealer$/,
  /^Host (?:rebuy|stack correction): .+ [+-][\d,]+ → [\d,]+$/,
  /^Host: .+ (?:sits out|returns)$/,
  /^Host (?:pauses|resumes) game$/,
  /^Host resumes saved game after server restart$/,
  /^Host issues session recovery for .+$/,
  /^Host's next-hand (?:blind settings|seating order) preserved through undo$/,
  /^Host undoes last action$/,
  /^Host ends game; unfinished wagers returned to contributors; stacks are final cash-outs$/,
  /^Clockwise seating order changes for next hand$/,
  /^Blinds change to [\d,]+ \/ [\d,]+$/,
];
const connection = new Connection({host: true, onState: render, onConnection: online => {
  $('#host-connection').textContent = online ? 'CONNECTED' : 'RECONNECTING';
  $('#host-connection').classList.toggle('offline', !online);
  updateDisabled();
}});

function error(message = '') {
  for (const id of ['#host-error', '#settings-error', '#seating-error', '#stack-error']) { $(id).textContent = message; $(id).hidden = !message; }
}
function betweenHands() { return ['lobby', 'complete'].includes(state?.phase); }
function playerName(id) { return state.players.find(p => p.id === id)?.name || '—'; }
function badges(player) {
  return [[state.dealer,'D'],[state.small_blind,'SB'],[state.big_blind,'BB']].filter(([id]) => id === player.id).map(([,label]) => `<span class="position-badge">${label}</span>`).join('');
}
function updateDisabled() {
  $$('.host-main button, .host-header button, .side-panel button').forEach(button => {
    if (!button.dataset.allowedOffline) button.disabled = busy || !connection?.online || button.dataset.unavailable === 'true';
  });
  $('#stack-save').disabled = busy || !connection?.online || !betweenHands() || !state?.players.some(p => p.id === stackPlayer);
}
function fillSettings() {
  const c = state.config;
  const blinds = state.pending_blinds || c;
  $('#small-blind').value = blinds.small_blind;
  $('#big-blind').value = blinds.big_blind;
  $('#default-stack').value = c.starting_stack;
  $('#individual-stacks').checked = c.individual_stacks;
  $('#allow-rebuys').checked = c.rebuys;
  seatingEdited = false;
  renderSeating();
}
function renderSeating() {
  const current = state.players.map(p => p.id), saved = state.pending_seating || current;
  if (!seatingEdited) seatingOrder = [...saved];
  else seatingOrder = [...seatingOrder.filter(id => current.includes(id)), ...current.filter(id => !seatingOrder.includes(id))];
  $('#seating-settings').hidden = !data.created || state.phase === 'ended';
  $('#seating-scheduled').hidden = !state.pending_seating;
  $('#seating-scheduled').textContent = state.pending_seating ? `Next hand: ${state.pending_seating.map(playerName).join(' → ')}` : '';
  $('#seating-list').innerHTML = seatingOrder.map((id, index) => `<li><span class="seat-number">${String(index + 1).padStart(2, '0')}</span><strong>${esc(playerName(id))}</strong><div class="seat-controls"><button type="button" data-seat-move="-1" data-id="${id}" aria-label="Move ${esc(playerName(id))} counterclockwise" title="Move counterclockwise" data-unavailable="${index === 0}">↑</button><button type="button" data-seat-move="1" data-id="${id}" aria-label="Move ${esc(playerName(id))} clockwise" title="Move clockwise" data-unavailable="${index === seatingOrder.length - 1}">↓</button><span class="seat-controls-divider" aria-hidden="true">|</span><button type="button" class="quiet-danger" data-seat-action="remove" data-id="${id}" aria-label="Remove ${esc(playerName(id))}" title="Remove player" data-unavailable="${!betweenHands()}">×</button><button type="button" data-seat-action="stack" data-id="${id}" aria-label="Set chips for ${esc(playerName(id))}" title="Set chips" data-unavailable="${!betweenHands()}"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><ellipse cx="16" cy="5" rx="6" ry="2"/><path d="M22 5v12c0 1.1-2.7 2-6 2M22 9c0 1.1-2.7 2-6 2M22 13c0 1.1-2.7 2-6 2"/><circle cx="8.5" cy="14" r="7"/><circle cx="8.5" cy="14" r="4.3"/><path d="M8.5 7v1.5M8.5 19.5V21M1.5 14H3M14 14h1.5M3.55 9.05l1.06 1.06M12.39 17.89l1.06 1.06M3.55 18.95l1.06-1.06M12.39 10.11l1.06-1.06"/></svg></button></div></li>`).join('');
  $('#save-seating').dataset.unavailable = String(seatingOrder.join(',') === saved.join(','));
  $('#reset-seating').dataset.unavailable = String(seatingOrder.join(',') === current.join(','));
}
function render(next) {
  data = next;
  state = next.state;
  if (!state) return;
  const created = next.created, lobby = state.phase === 'lobby', ended = state.phase === 'ended', complete = state.phase === 'complete';
  if (!initializedSettings) { fillSettings(); initializedSettings = true; }
  const stakes = `${n(state.config.small_blind)} / ${n(state.config.big_blind)}`;
  const nextBlinds = state.pending_blinds ? `${n(state.pending_blinds.small_blind)} / ${n(state.pending_blinds.big_blind)}` : null;
  $('#host-subtitle').textContent = !created ? 'Create a game to get started.' : ended ? 'Game ended · Final stacks' : `${stakes} blinds · ${state.players.length} players${nextBlinds ? ` · Next hand: ${nextBlinds}` : ''}`;
  $('#empty-table').hidden = created;
  $('#resume-banner').hidden = !next.recovery_required;
  $('#buyin-settings').hidden = created && !lobby && !ended;
  $$('#buyin-settings input').forEach(input => input.disabled = created && !lobby && !ended);
  $('#default-stack').required = !created || lobby || ended;
  $('#save-settings').textContent = !created ? 'CREATE GAME' : ended ? 'CREATE NEW GAME' : lobby ? 'SAVE SETTINGS' : 'SAVE BLINDS';
  $('#blind-current').textContent = `Current blinds ${stakes}`;
  $('#blind-scheduled').hidden = !nextBlinds;
  $('#blind-scheduled').textContent = nextBlinds ? `Next hand ${nextBlinds}` : '';
  renderSeating();
  $('#players-panel').hidden = !created;
  $('#host-top-actions').hidden = !created || ended;
  $('#pause-button').hidden = lobby;
  $('#undo-button').hidden = lobby;
  $('#pause-button').textContent = state.paused ? 'RESUME' : 'PAUSE';
  $('#undo-button').dataset.unavailable = String(!state.can_undo || next.recovery_required);
  $('#game-metrics').hidden = !created || lobby;
  $('#total-pot').textContent = n(state.total_pot);
  $('#round-name').textContent = state.paused ? 'PAUSED' : phaseNames[state.phase];
  $('#current-bet').textContent = n(state.highest_bet);
  $('#hand-number').textContent = String(state.hand_number).padStart(2, '0');
  $('#player-count').textContent = `${state.players.length} / 10`;
  $('#empty-seats').hidden = !!state.players.length;
  $('#seating-note').hidden = !betweenHands();
  $('#players-list').innerHTML = state.players.map((p, index) => {
    const active = state.actor === p.id;
    const status = p.sitting_out ? 'SITTING OUT' : !p.in_hand && !lobby && !complete && !ended ? 'NEXT HAND' : p.folded && !complete && !ended ? 'FOLDED' : p.all_in ? 'ALL-IN' : active ? state.paused ? 'PAUSED' : 'TO ACT' : p.stack === 0 ? 'NO CHIPS' : 'READY';
    const order = betweenHands() ? `<div class="seat-arrows"><button data-move="-1" data-id="${p.id}" aria-label="Move ${esc(p.name)} counterclockwise" ${index === 0 ? 'data-unavailable="true"' : ''}>↑</button><button data-move="1" data-id="${p.id}" aria-label="Move ${esc(p.name)} clockwise" ${index === state.players.length - 1 ? 'data-unavailable="true"' : ''}>↓</button></div>` : '';
    const dealerButton = lobby ? `<button class="dealer-select ${state.dealer === p.id ? 'selected' : ''}" data-dealer="${p.id}" title="Choose initial dealer" aria-label="Choose ${esc(p.name)} as dealer">D</button>` : '';
    return `<tr class="${active ? 'acting-row' : ''}"><td><div class="seat-cell"><span class="seat-number">${String(index + 1).padStart(2,'0')}</span>${order}<div class="seat-person"><strong>${esc(p.name)}</strong><span class="presence ${p.connected ? 'online' : ''}"><span class="live-dot"></span>${p.connected ? 'Connected' : 'Disconnected'}</span></div><span class="badges">${lobby ? dealerButton : badges(p)}</span></div></td><td class="table-stack">${n(p.stack)}</td><td class="table-contribution"><span class="committed-value">${n(p.contribution)}</span></td><td><span class="status-pill ${active ? 'active' : ''}">${status}</span></td></tr>`;
  }).join('');
  const history = created ? state.history.filter(line => !administrativeHistory.some(pattern => pattern.test(line))).slice(-30).reverse() : [];
  $('#history-empty').hidden = history.length > 0;
  $('#history-list').innerHTML = history.map((line, i) => `<li><span class="activity-dot ${i === 0 ? 'latest' : ''}"></span><span>${esc(line)}</span></li>`).join('');
  $('#player-url').textContent = next.player_url.replace(/^http:\/\//, '');
  $('#player-url').href = next.player_url;
  const showdown = state.phase === 'showdown' && !state.cards_pending;
  $('#showdown-panel').hidden = !showdown;
  if (showdown) renderWinners();
  if (preview && preview.revision !== next.revision) { $('#payout-dialog').close(); preview = null; }
  if ($('#stack-dialog').open && (!betweenHands() || !state.players.some(p => p.id === stackPlayer))) $('#stack-dialog').close();
  updateDisabled();
}

function renderWinners() {
  const checked = new Set($$('#pot-winners input:checked').map(el => `${el.dataset.pot}:${el.value}`));
  $('#pot-winners').innerHTML = state.pots.map((pot, index) => `<fieldset class="pot-selection"><legend>${index ? `SIDE POT ${index}` : 'MAIN POT'} <strong>${n(pot.amount)}</strong></legend>${pot.eligible.map(id => `<label class="winner-option"><input type="checkbox" data-pot="${index}" value="${id}" ${pot.eligible.length === 1 || checked.has(`${index}:${id}`) ? 'checked' : ''} ${pot.eligible.length === 1 ? 'disabled' : ''}><span>${esc(playerName(id))}</span>${pot.eligible.length === 1 ? '<small>AUTOMATIC AWARD</small>' : ''}</label>`).join('')}</fieldset>`).join('');
}
async function command(name, args = {}) {
  if (busy) return;
  busy = true;
  error(); updateDisabled();
  try { return await connection.command(name, args); }
  catch (err) { error(err.message); return null; }
  finally { busy = false; updateDisabled(); }
}
function confirm(title, text, label = 'CONFIRM') {
  const dialog = $('#host-confirm');
  $('#host-confirm-title').textContent = title;
  $('#host-confirm-text').textContent = text;
  $('#host-confirm-yes').textContent = label;
  dialog.showModal();
  return new Promise(resolve => {
    let agreed = false;
    $('#host-confirm-yes').onclick = () => { agreed = true; dialog.close(); };
    $('#host-confirm-cancel').onclick = () => dialog.close();
    dialog.addEventListener('close', () => resolve(agreed), {once:true});
  });
}
$('#setup-form').onsubmit = async event => {
  event.preventDefault();
  const config = {small_blind:Number($('#small-blind').value), big_blind:Number($('#big-blind').value), starting_stack:Number($('#default-stack').value), individual_stacks:$('#individual-stacks').checked, rebuys:$('#allow-rebuys').checked};
  if (!data.created || state.phase === 'ended') {
    if (data.created && !await confirm('Create a fresh table?', 'This replaces the previous game and clears all player sessions.', 'CREATE NEW GAME')) return;
    if (await command('new_game', {config, confirmed:true})) $('#settings-sidebar').close();
  } else {
    const result = state.phase === 'lobby' ? await command('configure', {config}) : await command('set_blinds', {small_blind:config.small_blind, big_blind:config.big_blind});
    if (result) $('#settings-sidebar').close();
  }
};
$('#seating-list').onclick = async event => {
  const button = event.target.closest('button');
  if (!button || button.disabled) return;
  const id = button.dataset.id, action = button.dataset.seatAction;
  if (action) {
    if (action === 'stack') { openStack(id); return; }
    if (action === 'remove') await removePlayer(id);
    ($(`#seating-list [data-seat-action="${action}"][data-id="${id}"]`) || $('#seating-title')).focus();
    return;
  }
  const index = seatingOrder.indexOf(button.dataset.id), target = index + Number(button.dataset.seatMove);
  if (index < 0 || target < 0 || target >= seatingOrder.length) return;
  [seatingOrder[index], seatingOrder[target]] = [seatingOrder[target], seatingOrder[index]];
  seatingEdited = true;
  renderSeating(); updateDisabled();
};
$('#reset-seating').onclick = () => {
  seatingOrder = state.players.map(p => p.id);
  seatingEdited = true;
  renderSeating(); updateDisabled();
};
$('#save-seating').onclick = async () => {
  if (await command('seat', {order:seatingOrder})) {
    seatingEdited = false;
    renderSeating(); updateDisabled();
  }
};
$('#resume-button').onclick = () => command('resume_saved');
$('#pause-button').onclick = () => command('pause', {value: !state.paused});
$('#undo-button').onclick = async () => { if (await confirm('Undo the last action?', 'The complete state before the last action will be restored.', 'UNDO ACTION')) await command('undo_action', {confirmed:true}); };
$('#end-button').onclick = async () => { if (await confirm('End this game?', 'Any wagers in an unfinished hand will be returned to their contributors. Final stacks remain visible.', 'END GAME')) await command('end', {confirmed:true}); };
$('#players-list').onclick = async event => {
  const button = event.target.closest('button');
  if (!button) return;
  if (button.dataset.move) {
    const order = state.players.map(p => p.id), index = order.indexOf(button.dataset.id), target = index + Number(button.dataset.move);
    if (target < 0 || target >= order.length) return;
    [order[index], order[target]] = [order[target], order[index]];
    await command('seat', {order});
  } else if (button.dataset.dealer) await command('select_dealer', {player_id:button.dataset.dealer});
};
async function removePlayer(id) {
  if (await confirm('Remove this player?', `${playerName(id)} will leave the table and cash out their remaining stack.`, 'REMOVE PLAYER')) {
    await command('remove', {player_id:id, confirmed:true});
  }
}
function openStack(id) {
  const player = state.players.find(p => p.id === id);
  if (!player || !betweenHands()) return;
  stackPlayer = id;
  error();
  $('#stack-title').textContent = `Set chips for ${player.name}`;
  $('#stack-current').textContent = `Current total: ${n(player.stack)}`;
  $('#stack-amount').value = player.stack;
  $('#stack-dialog').showModal();
  $('#stack-amount').select();
  updateDisabled();
}
$('#stack-form').onsubmit = async event => {
  event.preventDefault();
  if ($('#stack-save').disabled) return;
  const input = $('#stack-amount'), amount = Number(input.value);
  if (!input.value || !input.validity.valid || !Number.isSafeInteger(amount)) {
    $('#stack-error').textContent = 'Enter a whole chip amount from 0 to 9,999,999,999.';
    $('#stack-error').hidden = false;
    input.focus();
    return;
  }
  if (await command('stack', {player_id:stackPlayer, amount, confirmed:true})) $('#stack-dialog').close();
};
$('#stack-cancel').onclick = $('#stack-close').onclick = () => $('#stack-dialog').close();
$('#stack-dialog').addEventListener('close', () => {
  const button = $(`#seating-list [data-seat-action="stack"][data-id="${stackPlayer}"]`);
  (button && !button.disabled ? button : $('#seating-title')).focus();
  stackPlayer = null;
});
$$('#host-confirm, #stack-dialog').forEach(dialog => dialog.addEventListener('click', event => {
  const dialog = event.currentTarget, rect = dialog.getBoundingClientRect();
  if (event.target === dialog && (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom)) dialog.close();
}));
async function copy(text, button) {
  try { await navigator.clipboard.writeText(text); button.textContent = 'COPIED'; setTimeout(() => button.textContent = 'COPY', 1800); }
  catch { await confirm('Copy this link', text, 'DONE'); }
}
$('#copy-url').onclick = event => copy(data.player_url, event.currentTarget);
function openPanel(id) {
  error();
  if (id === 'settings-sidebar' && state) fillSettings();
  $$('.side-panel').forEach(panel => { if (panel.open) panel.close(); });
  $(`#${id}`).showModal();
  if (id === 'settings-sidebar') $('#settings-sidebar').scrollTop = 0;
  $(`[aria-controls="${id}"]`).setAttribute('aria-expanded', 'true');
  updateDisabled();
}
$('#join-toggle').onclick = () => openPanel('join-sidebar');
$('#history-toggle').onclick = () => openPanel('history-sidebar');
$('#settings-toggle').onclick = () => openPanel('settings-sidebar');
$('#create-table').onclick = () => openPanel('settings-sidebar');
$$('[data-close-panel]').forEach(button => button.onclick = () => $(`#${button.dataset.closePanel}`).close());
$$('.side-panel').forEach(panel => {
  panel.addEventListener('close', () => {
    const toggle = $(`[aria-controls="${panel.id}"]`);
    toggle.setAttribute('aria-expanded', 'false');
    if (!$$('.side-panel').some(other => other.open)) toggle.focus();
  });
  panel.addEventListener('click', event => {
    const rect = panel.getBoundingClientRect();
    if (event.target === panel && (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom)) panel.close();
  });
});

$('#showdown-form').onsubmit = async event => {
  event.preventDefault(); error();
  selectedWinners = {};
  $$('#pot-winners input:checked').forEach(el => (selectedWinners[el.dataset.pot] ||= []).push(el.value));
  try {
    preview = await api('/api/preview', {revision:data.revision, winners:selectedWinners});
    $('#payout-preview').innerHTML = preview.pots.map((pot,i) => `<section class="preview-pot"><div class="eyebrow">${i ? `SIDE POT ${i}` : 'MAIN POT'} · ${n(pot.amount)}</div>${Object.entries(pot.awards).map(([id, amount]) => `<div class="payout-line"><span>${esc(playerName(id))}</span><strong>+${n(amount)}</strong></div>`).join('')}</section>`).join('') + `<div class="eyebrow payout-total-label">TOTAL RECEIVED</div>` + Object.entries(preview.awards).map(([id, amount]) => `<div class="payout-line"><span>${esc(playerName(id))}</span><strong>+${n(amount)}</strong></div>`).join('');
    $('#payout-dialog').showModal();
  } catch (err) { error(err.message); }
};
$('#payout-cancel').onclick = () => $('#payout-dialog').close();
$('#payout-confirm').onclick = async () => { if (preview?.revision !== data.revision) return; $('#payout-dialog').close(); await command('payout', {winners:selectedWinners, confirmed:true}); };
connection.sync().catch(err => error(err.message));
