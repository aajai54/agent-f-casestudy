import { useSearchParams } from 'react-router-dom'
import type { TabItem } from '../components/ui/Tabs'

/** The tab in the URL, so that reload, links and the back button work. */
export function useTab(items: TabItem[]) {
  const [params, setParams] = useSearchParams()
  const requested = params.get('tab')
  const active = items.find(({ id }) => id === requested)?.id ?? items[0].id
  const setActive = (tab: string) => setParams({ tab })
  return { active, setActive, params, setParams }
}
