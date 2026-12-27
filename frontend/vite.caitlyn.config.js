// Build de l'appli de l'enfant (page "Apprendre - <prenom>", PWA) : meme code que l'assistant, entree caitlyn.html,
// sortie dist-caitlyn, API sur la meme origine (/api, relayee par son nginx : nginx.caitlyn.conf).
// Le prenom n'est jamais dans le depot : APP_TITLE est donne au build (Dockerfile.caitlyn), sinon "Apprendre".
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const title = process.env.APP_TITLE || 'Apprendre'
// Variables VITE_* lues par Vite : dans le code (import.meta.env) et dans caitlyn.html (%VITE_APP_TITLE%).
process.env.VITE_APP_TITLE = title
process.env.VITE_API_BASE = '/api'

const manifest = {
  name: title,
  short_name: title,
  description: 'Lecture, nombres et aventure',
  lang: 'fr',
  start_url: '/',
  scope: '/',
  display: 'standalone',
  orientation: 'any',
  background_color: '#fff1f8',
  theme_color: '#ec4899',
  icons: [
    { src: '/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
    { src: '/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
    { src: '/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' }
  ]
}

export default defineConfig({
  plugins: [
    vue(),
    {
      name: 'caitlyn-manifest',
      generateBundle() {
        this.emitFile({ type: 'asset', fileName: 'manifest.webmanifest', source: JSON.stringify(manifest, null, 2) })
      }
    }
  ],
  publicDir: 'public-caitlyn',
  build: {
    outDir: 'dist-caitlyn',
    emptyOutDir: true,
    rollupOptions: { input: 'caitlyn.html' }
  },
  // En dev, /api va au backend local (en prod : nginx.caitlyn.conf, qui filtre les routes)
  server: { port: 5182, proxy: { '/api': 'http://localhost:8088' } }
})
