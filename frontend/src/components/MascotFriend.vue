<template>
  <div class="mascot" :class="[mood, { small }]">
    <svg viewBox="0 0 200 190" aria-hidden="true">
      <!-- Queue de luciole : le bout brille -->
      <g class="tail">
        <path d="M128 150 C176 160 190 120 172 92 C168 116 150 128 126 130 Z" fill="#f2813a" />
        <circle class="halo" cx="173" cy="88" r="24" fill="#ffe66b" />
        <circle cx="173" cy="88" r="12" fill="#fff3a8" />
      </g>
      <!-- Petites ailes -->
      <g fill="#cfeeff" stroke="#8cc9ea" stroke-width="2">
        <ellipse cx="54" cy="118" rx="24" ry="12" transform="rotate(24 54 118)" />
        <ellipse cx="142" cy="116" rx="22" ry="11" transform="rotate(-28 142 116)" />
      </g>
      <!-- Corps -->
      <ellipse cx="98" cy="142" rx="36" ry="36" fill="#f2813a" />
      <ellipse cx="98" cy="150" rx="22" ry="25" fill="#fff4e6" />
      <ellipse cx="80" cy="178" rx="15" ry="8" fill="#7a3b1d" />
      <ellipse cx="116" cy="178" rx="15" ry="8" fill="#7a3b1d" />
      <path class="arm" d="M128 132 Q150 126 152 108" fill="none" stroke="#f2813a" stroke-width="13" stroke-linecap="round" />
      <path d="M68 132 Q54 142 62 156" fill="none" stroke="#f2813a" stroke-width="13" stroke-linecap="round" />
      <!-- Tete -->
      <g class="head">
        <path d="M50 58 L44 12 L84 36 Z" fill="#f2813a" />
        <path d="M146 58 L152 12 L112 36 Z" fill="#f2813a" />
        <path d="M55 48 L52 25 L72 37 Z" fill="#7a3b1d" />
        <path d="M141 48 L144 25 L124 37 Z" fill="#7a3b1d" />
        <path d="M98 28 C140 28 158 54 152 78 C146 102 118 116 98 116 C78 116 50 102 44 78 C38 54 56 28 98 28 Z" fill="#f58d47" />
        <path d="M44 78 C62 70 84 78 98 96 C112 78 134 70 152 78 C146 102 118 116 98 116 C78 116 50 102 44 78 Z" fill="#fff4e6" />
        <g v-if="mood === 'happy'" fill="none" stroke="#33201a" stroke-width="5" stroke-linecap="round">
          <path d="M66 70 Q74 60 82 70" />
          <path d="M114 70 Q122 60 130 70" />
        </g>
        <g v-else class="eyes" fill="#33201a">
          <ellipse cx="74" cy="68" rx="7" ry="9" />
          <ellipse cx="122" cy="68" rx="7" ry="9" />
          <circle cx="77" cy="64" r="2.6" fill="#fff" />
          <circle cx="125" cy="64" r="2.6" fill="#fff" />
        </g>
        <circle cx="60" cy="86" r="6" fill="#ffb3a1" opacity="0.8" />
        <circle cx="136" cy="86" r="6" fill="#ffb3a1" opacity="0.8" />
        <ellipse cx="98" cy="88" rx="7" ry="5" fill="#33201a" />
        <path v-if="mood === 'happy'" d="M84 96 Q98 114 112 96 Z" fill="#b3402f" stroke="#33201a" stroke-width="2.5" stroke-linejoin="round" />
        <path v-else d="M87 98 Q98 107 109 98" fill="none" stroke="#33201a" stroke-width="3.5" stroke-linecap="round" />
      </g>
      <!-- Etincelles de joie -->
      <g v-if="mood === 'happy'" class="sparks" fill="#ffc933">
        <path d="M22 40 l4 10 10 4 -10 4 -4 10 -4 -10 -10 -4 10 -4 Z" />
        <path d="M178 30 l3 8 8 3 -8 3 -3 8 -3 -8 -8 -3 8 -3 Z" />
        <path d="M24 108 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3 Z" />
      </g>
    </svg>
    <p v-if="$slots.default" class="bubble"><slot /></p>
  </div>
</template>

<script setup>
// La mascotte du parcours : un petit renard-luciole dessine pour l'appli. Humeurs : "idle" (repos),
// "happy" (c'est reussi), "cheer" (on encourage). Ce qu'elle dit est dans le slot.
defineProps({
  mood: { type: String, default: 'idle', validator: m => ['idle', 'happy', 'cheer'].includes(m) },
  small: { type: Boolean, default: false }
})
</script>

<style scoped>
.mascot { display: flex; align-items: center; justify-content: center; gap: 6px; max-width: 100%; }
svg { width: 150px; flex: none; overflow: visible; }
.small svg { width: 104px; }
.bubble {
  position: relative;
  margin: 0 0 20px 8px;
  padding: 12px 18px;
  border-radius: 18px;
  background: #fff;
  border: 2px solid color-mix(in srgb, var(--accent) 35%, white);
  font-size: 20px;
  font-weight: 700;
  text-align: left;
  min-width: 0;
}
.bubble::before {
  content: '';
  position: absolute;
  left: -9px;
  top: calc(50% - 8px);
  width: 14px;
  height: 14px;
  background: inherit;
  border: inherit;
  border-top: none;
  border-right: none;
  transform: rotate(45deg);
}
.head, .arm, .tail, .eyes, .halo { transform-box: fill-box; }
.head { transform-origin: 50% 90%; }
.arm { transform-origin: 0% 100%; }
.tail { transform-origin: 0% 100%; }
.eyes, .halo { transform-origin: center; }
.halo { opacity: 0.45; animation: glow 2.4s ease-in-out infinite; }
.eyes { animation: blink 4.5s infinite; }
.idle svg { animation: float 3.2s ease-in-out infinite; }
.happy svg { animation: jump 0.6s ease-out 2; }
.happy .arm { animation: wave 0.3s ease-in-out 4 alternate; }
.happy .tail { animation: wag 0.3s ease-in-out 4 alternate; }
.happy .halo { animation-duration: 0.6s; }
.happy .sparks { animation: sparkle 1.2s ease-out both; }
.cheer .head { animation: nod 0.7s ease-in-out 2; }
.cheer .arm { animation: wave 0.5s ease-in-out 4 alternate; }
@keyframes glow { 50% { opacity: 0.85; transform: scale(1.2); } }
@keyframes blink { 0%, 94%, 100% { transform: scaleY(1); } 97% { transform: scaleY(0.1); } }
@keyframes float { 50% { transform: translateY(-5px); } }
@keyframes jump { 40% { transform: translateY(-22px) scale(1.04); } 80% { transform: translateY(0) scale(1.03, 0.96); } }
@keyframes wave { to { transform: rotate(-28deg); } }
@keyframes wag { to { transform: rotate(10deg); } }
@keyframes nod { 50% { transform: rotate(7deg); } }
@keyframes sparkle { from { opacity: 0; } 40% { opacity: 1; } to { opacity: 0.85; } }
@media (max-width: 480px) {
  svg { width: 110px; }
  .small svg { width: 80px; }
  .bubble { font-size: 17px; padding: 10px 14px; }
}
@media (prefers-reduced-motion: reduce) {
  svg, svg * { animation: none !important; }
}
</style>
