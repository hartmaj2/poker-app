import {$, $$, api, Connection, escapeHTML as esc, number as n} from './common.js';

let data, state, selectedPlayer, preview, selectedWinners, initializedSettings = false, busy = false;
let seatingOrder = [], seatingEdited = false;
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
  for (const id of ['#host-error', '#settings-error', '#seating-error']) { $(id).textContent = message; $(id).hidden = !message; }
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
  $('#seating-current').textContent = `Current: ${current.map(playerName).join(' → ') || 'No players seated.'}`;
  $('#seating-scheduled').hidden = !state.pending_seating;
  $('#seating-scheduled').textContent = state.pending_seating ? `Next hand: ${state.pending_seating.map(playerName).join(' → ')}` : '';
  $('#seating-effective').textContent = betweenHands() ? 'Arrange players clockwise. Saving applies the order for the next hand.' : `Arrange players clockwise for hand ${state.hand_number + 1}. This hand keeps the current order.`;
  $('#seating-list').innerHTML = seatingOrder.map((id, index) => `<li><span class="seat-number">${String(index + 1).padStart(2, '0')}</span><strong>${esc(playerName(id))}</strong><div class="seating-arrows"><button type="button" data-seat-move="-1" data-id="${id}" aria-label="Move ${esc(playerName(id))} counterclockwise" data-unavailable="${index === 0}">↑</button><button type="button" data-seat-move="1" data-id="${id}" aria-label="Move ${esc(playerName(id))} clockwise" data-unavailable="${index === seatingOrder.length - 1}">↓</button></div></li>`).join('');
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
  $('#blind-effective').textContent = !created || lobby || ended ? 'Choose the blinds for your table.' : complete ? 'These blinds apply when you start the next hand.' : `Changes apply from hand ${state.hand_number + 1}. This hand keeps ${stakes}.`;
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
    return `<tr class="${active ? 'acting-row' : ''}"><td><div class="seat-cell"><span class="seat-number">${String(index + 1).padStart(2,'0')}</span>${order}<div class="seat-person"><strong>${esc(p.name)}</strong><span class="presence ${p.connected ? 'online' : ''}"><span class="live-dot"></span>${p.connected ? 'Connected' : 'Disconnected'}</span></div><span class="badges">${lobby ? dealerButton : badges(p)}</span></div></td><td class="table-stack">${n(p.stack)}</td><td class="table-contribution"><span class="committed-value">${n(p.contribution)}</span></td><td><span class="status-pill ${active ? 'active' : ''}">${status}</span></td><td><button class="manage-player" data-manage="${p.id}" aria-label="Manage ${esc(p.name)}">···</button></td></tr>`;
  }).join('');
  renderFlow();
  const history = created ? state.history.filter(line => !administrativeHistory.some(pattern => pattern.test(line))).slice(-30).reverse() : [];
  $('#history-empty').hidden = history.length > 0;
  $('#history-list').innerHTML = history.map((line, i) => `<li><span class="activity-dot ${i === 0 ? 'latest' : ''}"></span><span>${esc(line)}</span></li>`).join('');
  $('#player-url').textContent = next.player_url.replace(/^http:\/\//, '');
  $('#player-url').href = next.player_url;
  const showdown = state.phase === 'showdown' && !state.cards_pending;
  $('#showdown-panel').hidden = !showdown;
  if (showdown) renderWinners();
  if (preview && preview.revision !== next.revision) { $('#payout-dialog').close(); preview = null; }
  if (selectedPlayer && $('#manage-dialog').open) refreshManage();
  updateDisabled();
}

function renderFlow() {
  const flow = $('#hand-flow'), active = state.players.filter(p => !p.sitting_out && p.stack > 0);
  flow.hidden = !data.created || data.recovery_required || state.phase === 'ended' || (state.phase === 'showdown' && !state.cards_pending);
  $('#flow-actions').innerHTML = '';
  $('#flow-label').textContent = 'NEXT UP';
  if (betweenHands()) {
    $('#flow-title').textContent = state.phase === 'lobby' ? 'Ready to play' : 'Hand complete';
    $('#flow-description').textContent = active.length < 2 ? 'At least two players with chips are needed.' : state.phase === 'complete' ? state.summary.join(' · ') : 'Set the seating order, then start the game.';
    $('#flow-actions').innerHTML = `<button class="positive" id="start-hand" data-unavailable="${active.length < 2}">${state.phase === 'lobby' ? 'START GAME' : 'START NEXT HAND'} ↗</button>`;
    $('#start-hand').onclick = () => command('start_hand');
  } else if (state.paused) {
    $('#flow-title').textContent = 'Paused';
    $('#flow-description').textContent = 'Resume when everyone is ready.';
  } else if (state.cards_pending) {
    $('#flow-label').textContent = 'DEALER';
    $('#flow-title').textContent = state.dealer_task?.title || 'Confirm the deal';
    $('#flow-description').textContent = `${playerName(state.dealer)} · ${state.dealer_task?.detail || ''}`;
    $('#flow-actions').innerHTML = '<button class="positive" id="confirm-deal">CARDS DEALT</button>';
    $('#confirm-deal').onclick = () => command('confirm_deal');
  } else {
    $('#flow-label').textContent = 'ACTION ON';
    $('#flow-title').textContent = playerName(state.actor);
    $('#flow-description').textContent = 'Waiting for their bet.';
    $('#flow-actions').innerHTML = '<button id="resolve-turn">RESOLVE TURN</button>';
    $('#resolve-turn').onclick = resolveTurn;
  }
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
$('#seating-list').onclick = event => {
  const button = event.target.closest('button[data-seat-move]');
  if (!button || button.disabled) return;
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
  else if (button.dataset.manage) {
    selectedPlayer = button.dataset.manage;
    $('#recovery-result').hidden = true;
    $('#manage-error').textContent = '';
    refreshManage(true);
    $('#manage-dialog').showModal();
  }
};
function refreshManage(initial = false) {
  const player = state.players.find(p => p.id === selectedPlayer);
  if (!player) { $('#manage-dialog').close(); return; }
  $('#manage-title').textContent = player.name;
  $('#manage-info').textContent = `Stack ${n(player.stack)} · ${player.connected ? 'Connected' : 'Disconnected'}`;
  $('#manage-between').hidden = !betweenHands();
  if (initial) $('#manage-amount').value = player.stack;
  $('#rebuy-player').hidden = !state.config.rebuys;
  $('#sit-out-player').textContent = player.sitting_out ? 'SIT IN' : 'SIT OUT';
}
$('#manage-close').onclick = () => $('#manage-dialog').close();
async function chipChange(rebuy) {
  const amount = Number($('#manage-amount').value);
  if (!$('#manage-amount').value || !Number.isSafeInteger(amount) || amount < (rebuy ? 1 : 0)) { $('#manage-error').textContent = 'Enter a valid integer chip amount.'; return; }
  if (!await confirm(rebuy ? 'Add a rebuy?' : 'Correct this stack?', `${playerName(selectedPlayer)}: ${rebuy ? `add ${n(amount)} chips` : `set the stack to ${n(amount)}`}. This adjustment is recorded.`, 'CONFIRM CHIPS')) return;
  const result = await command('stack', {player_id:selectedPlayer, amount, rebuy, confirmed:true});
  if (result) $('#manage-dialog').close();
}
$('#correct-stack').onclick = () => chipChange(false);
$('#rebuy-player').onclick = () => chipChange(true);
$('#sit-out-player').onclick = async () => { const player = state.players.find(p => p.id === selectedPlayer); if (await command('sit_out', {player_id:player.id, value:!player.sitting_out})) $('#manage-dialog').close(); };
$('#remove-player').onclick = async () => {
  if (await confirm('Remove this player?', `${playerName(selectedPlayer)} will leave the table and cash out their remaining stack.`, 'REMOVE PLAYER')) {
    if (await command('remove', {player_id:selectedPlayer, confirmed:true})) $('#manage-dialog').close();
  }
};
$('#recover-player').onclick = async () => {
  if (!await confirm('Recover this seat?', 'Create a private one-time link for this player. Using it will sign out their previous browser.', 'ISSUE LINK')) return;
  const result = await command('recover_player', {player_id:selectedPlayer, confirmed:true});
  if (result?.recovery_url) { $('#recovery-result').hidden = false; $('#recovery-url').value = result.recovery_url; }
  else if (result) $('#manage-error').textContent = 'The previous link’s response was lost. Issue a new recovery link.';
};
async function copy(text, button) {
  try { await navigator.clipboard.writeText(text); button.textContent = 'COPIED'; setTimeout(() => button.textContent = 'COPY', 1800); }
  catch { await confirm('Copy this link', text, 'DONE'); }
}
$('#copy-recovery').onclick = event => copy($('#recovery-url').value, event.currentTarget);
$('#copy-url').onclick = event => copy(data.player_url, event.currentTarget);
function openPanel(id) {
  error();
  if (id === 'settings-sidebar' && state) fillSettings();
  $$('.side-panel').forEach(panel => { if (panel.open) panel.close(); });
  $(`#${id}`).showModal();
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

async function resolveTurn() {
  const actor = state.actor, actions = state.actor_actions, revision = data.revision;
  const action = actions.check ? 'check' : 'call';
  // Host chooses an explicit action; a missing player is never timed out.
  const allInCall = actions.call === state.players.find(p => p.id === actor)?.stack;
  const checkOrCall = await confirm(`Resolve ${playerName(actor)}’s turn`, `Choose ${actions.check ? 'check' : `call ${n(actions.call)}${allInCall ? ' (all-in)' : ''}`} on this player’s behalf, or cancel to choose fold.`, actions.check ? 'CHECK FOR PLAYER' : allInCall ? 'CONFIRM ALL-IN CALL' : 'CALL FOR PLAYER');
  if (revision !== data.revision) return;
  if (checkOrCall) await command('act', {player_id:actor, action, confirmed:true});
  else if (await confirm('Fold this player?', `Explicitly fold ${playerName(actor)} on their behalf.`, 'FOLD FOR PLAYER')) {
    if (revision === data.revision) await command('act', {player_id:actor, action:'fold'});
  }
}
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
