import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './theme.css'
import './styles.css'
import './account.css'
import './assessment.css'
import './recruitment.css'
import './intelligence.css'
import './institution.css'
import './product.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
