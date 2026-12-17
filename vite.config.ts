import { defineConfig } from 'vite'
export default defineConfig({
  server:{host:'127.0.0.1', port:5173, strictPort:true,
    watch:{ignored:['**/.cache/**','**/.packages/**','**/.local/**','**/dist/**']},
    fs:{allow:['src','node_modules','index.html']},
    proxy:{'/api': 'http://127.0.0.1:8000'}},
  build:{emptyOutDir:false}
})
