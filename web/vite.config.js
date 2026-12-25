import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// base './' so the built site works from any folder or S3/CloudFront path
export default defineConfig({ plugins: [react(), tailwindcss()], base: './' })
