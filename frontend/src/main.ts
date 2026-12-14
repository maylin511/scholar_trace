import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { setupElementPlus } from './element'
import router from './router'
import './style.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
setupElementPlus(app)
app.mount('#app')
