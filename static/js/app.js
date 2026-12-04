document.addEventListener('DOMContentLoaded', () => {
  const menu = document.getElementById('menu-toggle');
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebar-overlay');
  const toggleMenu = () => { sidebar?.classList.toggle('is-open'); overlay?.classList.toggle('is-open'); };
  menu?.addEventListener('click', toggleMenu);
  overlay?.addEventListener('click', toggleMenu);
  document.querySelectorAll('[data-confirm]').forEach(button => {
    button.addEventListener('click', event => {
      if (!window.confirm(button.dataset.confirm)) event.preventDefault();
    });
  });
  const canvas = document.getElementById('weather-chart');
  const script = document.getElementById('weather-data');
  if (canvas && script) {
    let rows = [];
    try { rows = JSON.parse(script.textContent); } catch (error) { rows = []; }
    const draw = () => {
      if (!rows.length) return;
      const rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.scale(dpr, dpr);
      const w = rect.width, h = rect.height;
      const pad = { left: 40, right: 17, top: 28, bottom: 35 };
      const cw = Math.max(10, w - pad.left - pad.right), ch = Math.max(10, h - pad.top - pad.bottom);
      const values = rows.map(row => Number(row.value));
      let min = Math.floor(Math.min(...values) - 3), max = Math.ceil(Math.max(...values) + 3);
      if (min === max) max = min + 1;
      const x = i => pad.left + cw * (rows.length === 1 ? .5 : i / (rows.length - 1));
      const y = v => pad.top + ch * (1 - (v - min) / (max - min));
      ctx.font = '11px DM Sans, Arial, sans-serif';
      ctx.textAlign = 'right';
      ctx.lineWidth = 1;
      for (let i = 0; i <= 4; i++) {
        const value = min + (max - min) * i / 4;
        const yy = y(value);
        ctx.strokeStyle = '#e8eef3';
        ctx.beginPath(); ctx.moveTo(pad.left, yy); ctx.lineTo(w - pad.right, yy); ctx.stroke();
        ctx.fillStyle = '#9caeb8'; ctx.fillText(Math.round(value) + '°', pad.left - 9, yy + 4);
      }
      ctx.textAlign = 'center';
      const every = Math.max(1, Math.ceil(rows.length / 7));
      rows.forEach((row, index) => {
        if (index % every === 0 || index === rows.length - 1) {
          ctx.fillStyle = '#a0b0bd'; ctx.fillText(row.label, x(index), h - 11);
        }
      });
      const grad = ctx.createLinearGradient(0, pad.top, 0, h - pad.bottom);
      grad.addColorStop(0, 'rgba(29,176,184,.22)'); grad.addColorStop(1, 'rgba(29,176,184,.005)');
      ctx.beginPath();
      rows.forEach((r, i) => i ? ctx.lineTo(x(i), y(values[i])) : ctx.moveTo(x(i), y(values[i])));
      ctx.lineTo(x(rows.length - 1), h - pad.bottom); ctx.lineTo(x(0), h - pad.bottom); ctx.closePath();
      ctx.fillStyle = grad; ctx.fill();
      ctx.beginPath();
      rows.forEach((r, i) => i ? ctx.lineTo(x(i), y(values[i])) : ctx.moveTo(x(i), y(values[i])));
      ctx.strokeStyle = '#18a6ad'; ctx.lineWidth = 2.5; ctx.lineJoin = 'round'; ctx.stroke();
      rows.forEach((r, i) => {
        ctx.beginPath(); ctx.arc(x(i), y(values[i]), 3, 0, Math.PI * 2);
        ctx.fillStyle = '#18a6ad'; ctx.fill();
        ctx.beginPath(); ctx.arc(x(i), y(values[i]), 1.2, 0, Math.PI * 2);
        ctx.fillStyle = '#fff'; ctx.fill();
      });
    };
    draw();
    if ('ResizeObserver' in window) new ResizeObserver(draw).observe(canvas);
    else window.addEventListener('resize', draw);
  }
});
