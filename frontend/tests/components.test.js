import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import Pagination from '../src/components/Pagination.vue'

describe('shared operational components', () => {
  it('keeps the current page visible for long server-side result sets', () => {
    const wrapper = mount(Pagination, { props: { current: 9, pageSize: 20, total: 400 } })
    expect(wrapper.find('.page-number.active').text()).toBe('9')
  })

  it('emits both model update and explicit change events', async () => {
    const wrapper = mount(Pagination, { props: { current: 1, pageSize: 20, total: 45 } })
    await wrapper.findAll('.page-number')[1].trigger('click')
    expect(wrapper.emitted('update:current')[0]).toEqual([2])
    expect(wrapper.emitted('change')[0]).toEqual([2])
  })
})
