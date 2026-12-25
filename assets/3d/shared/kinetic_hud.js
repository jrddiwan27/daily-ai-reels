/**
 * Shared Responsive 3D Video Kinetic 2-4 Word Punch Caption & Safe-Zone HUD.
 * Scales seamlessly across 1080x1920 (S=0.5) and 2160x3840 (S=1.0).
 * Displays ONLY the active 2-4 word spoken burst in millisecond lockstep with Whisper alignment.
 */
window.KineticHUD = {
  clamp(x, a = 0, b = 1) {
    return Math.max(a, Math.min(b, x));
  },
  easeOutBack(x) {
    const t = Math.max(0, Math.min(1, x));
    const c1 = 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
  },
  render(containerEl, timeline, t, options = {}) {
    const accent = options.accent || "#00FFAA";
    const scale = options.uiScale || 0.5;
    const bursts = timeline.bursts || [];
    let active = null;
    for (const b of bursts) {
      if (t >= b.display_start && t <= b.display_end) {
        active = b;
        break;
      }
    }
    if (!active) {
      containerEl.innerHTML = "";
      return;
    }

    const age = (t - active.start) / 0.14;
    const enterScale = 0.86 + 0.14 * this.easeOutBack(age);
    const enterOpacity = this.clamp((t - active.start) / 0.08, 0, 1);

    const mx = Math.round(16 * scale);
    const glowBlur = Math.round(42 * scale);
    const dropY = Math.round(12 * scale);
    const dropBlur = Math.round(34 * scale);

    const wordsHtml = active.words
      .map((w) => {
        const spoken = t >= w.start - 0.02;
        const isCurrent = t >= w.start - 0.02 && t <= w.end + 0.05;
        const wPop = isCurrent ? 1 + 0.09 * Math.sin(this.clamp((t - w.start) / 0.14) * Math.PI) : 1;
        const color = isCurrent ? accent : spoken ? "#FFFFFF" : "rgba(255,255,255,0.45)";
        const shadow = isCurrent
          ? `0 0 ${glowBlur}px ${accent}66, 0 ${dropY}px ${dropBlur}px rgba(0,0,0,0.85)`
          : `0 ${dropY}px ${dropBlur}px rgba(0,0,0,0.85)`;
        return `<span style="display:inline-block;margin:0 ${mx}px;color:${color};text-shadow:${shadow};transform:scale(${wPop.toFixed(3)})">${w.word}</span>`;
      })
      .join("");

    const badgeFont = Math.round(30 * scale);
    const badgeMb = Math.round(14 * scale);
    const speakerBadge = active.speaker
      ? `<div style="font-family:'JetBrainsMonoLocal','JetBrains Mono',monospace;font-size:${badgeFont}px;font-weight:800;letter-spacing:0.14em;text-transform:uppercase;color:${active.speaker === 'mentor' ? accent : '#38BDF8'};margin-bottom:${badgeMb}px;text-shadow:0 ${Math.round(6*scale)}px ${Math.round(20*scale)}px rgba(0,0,0,0.85)">${active.speaker === 'mentor' ? '● AI MENTOR' : '● YOU'}</div>`
      : "";

    const fontPx = Math.round(98 * scale);
    const padY = Math.round(18 * scale);
    const padX = Math.round(42 * scale);
    const rad = Math.round(36 * scale);
    const blur = Math.round(18 * scale);

    containerEl.innerHTML = `
      <div style="opacity:${enterOpacity.toFixed(2)};transform:scale(${enterScale.toFixed(3)});display:flex;flex-direction:column;align-items:center;text-align:center">
        ${speakerBadge}
        <div style="font-family:'GeistLocal','Plus Jakarta Sans',system-ui,sans-serif;font-weight:900;font-size:${fontPx}px;line-height:1.12;letter-spacing:-0.03em;padding:${padY}px ${padX}px;border-radius:${rad}px;background:rgba(8,10,16,0.56);backdrop-filter:blur(${blur}px);border:${Math.max(1, Math.round(2*scale))}px solid rgba(255,255,255,0.14)">
          ${wordsHtml}
        </div>
      </div>
    `;
  },
};
