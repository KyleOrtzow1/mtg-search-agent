import { render } from '@testing-library/react'
import { it, expect } from 'vitest'
import App from '../src/App'

it('renders without crashing', () => {
  const { container } = render(<App />)
  expect(container).toBeDefined()
})
