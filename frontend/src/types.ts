// 与后端 backend/app/schemas/status.py 的字段一一对应
export type RoomId = 'living_room' | 'bedroom'
export type DataSource = 'mock' | 'device'

export interface RoomStatus {
  room_id: RoomId
  temperature_c: number
  relative_humidity_pct: number
  illuminance_lux: number
  occupancy: boolean
  light_level: number
  fan_on: boolean
  data_source: DataSource
  last_updated: string
}

export interface SystemStatus {
  system_mode: string
  policy_mode: string
  data_source: DataSource
  rooms: RoomStatus[]
}

export interface HomeEvent {
  event_id: string
  timestamp: string
  room_id: RoomId | null
  type: string
  reason_code: string | null
  message: string
  source: DataSource | 'system'
}

export interface EventsResponse {
  events: HomeEvent[]
  note: string
}

export const ROOM_NAMES: Record<RoomId, string> = {
  living_room: '客厅',
  bedroom: '卧室',
}
