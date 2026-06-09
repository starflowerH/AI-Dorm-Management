import apiClient from './api'

export interface ExplicitPreferenceRequest {
  user_id: string
  room_id: string
  sleep_time: string
  ac_temp_preference: number
  noise_tolerance_level: number
}

export interface PreferenceSaveResponse {
  userId: string
  roomId: string
  sleepTime: string
  acTempPreference: number
  noiseToleranceLevel: number
  saved: boolean
}

export interface FullPreferenceData {
  room_id: string
  // 作息
  sleepTime: string
  wakeTime: string
  expectedSleepTime: string
  expectedWakeTime: string
  weekendDiff: string
  alarmHabit: string
  napHabit: boolean
  stayUpLate: boolean
  // 卫生
  cleanliness: string
  cleanLevel: number
  showerFreq: string
  clothesWash: string
  trashDuty: string
  // 饮食
  mealRegularity: string
  strongFood: string
  deliveryFreq: string
  // 环境
  tempPreference: string
  windowVentilation: boolean
  lightPreference: string
  acHabit: string
  nightLight: string
  // 噪音
  noiseSensitivity: string
  useHeadphones: boolean
  gameVideoSound: boolean
  videoCallTolerance: string
  videoCallFreq: string
  // 社交
  personality: string
  bringFriends: string
  smoking: boolean
  snoring: boolean
  hasPartner: boolean
  partnerCallFreq: string
  // 学习
  studyLocation: string
  quietStudy: boolean
  examBehavior: string
  remoteWork: boolean
  roomTime: string
  // 共享
  itemSharing: string
  borrowTolerance: string
  eatNearDesk: string
  publicSpace: string
  // 沟通
  conflictResolution: string
  covenantWillingness: boolean
  dutySystem: string
  // 特殊
  specialSchedule: string
}

// Convert camelCase keys to snake_case for backend
// Convert snake_case keys from backend to camelCase for frontend
function fromSnakeCase(data: Record<string, any>): FullPreferenceData {
  const map: Record<string, string> = {
    sleep_time: 'sleepTime',
    wake_time: 'wakeTime',
    expected_sleep_time: 'expectedSleepTime',
    expected_wake_time: 'expectedWakeTime',
    weekend_diff: 'weekendDiff',
    alarm_habit: 'alarmHabit',
    nap_habit: 'napHabit',
    stay_up_late: 'stayUpLate',
    clean_level: 'cleanLevel',
    shower_freq: 'showerFreq',
    clothes_wash: 'clothesWash',
    trash_duty: 'trashDuty',
    meal_regularity: 'mealRegularity',
    strong_food: 'strongFood',
    delivery_freq: 'deliveryFreq',
    temp_preference: 'tempPreference',
    window_ventilation: 'windowVentilation',
    light_preference: 'lightPreference',
    ac_habit: 'acHabit',
    night_light: 'nightLight',
    noise_sensitivity: 'noiseSensitivity',
    use_headphones: 'useHeadphones',
    game_video_sound: 'gameVideoSound',
    video_call_tolerance: 'videoCallTolerance',
    video_call_freq: 'videoCallFreq',
    bring_friends: 'bringFriends',
    study_location: 'studyLocation',
    quiet_study: 'quietStudy',
    exam_behavior: 'examBehavior',
    remote_work: 'remoteWork',
    room_time: 'roomTime',
    item_sharing: 'itemSharing',
    borrow_tolerance: 'borrowTolerance',
    eat_near_desk: 'eatNearDesk',
    public_space: 'publicSpace',
    conflict_resolution: 'conflictResolution',
    covenant_willingness: 'covenantWillingness',
    duty_system: 'dutySystem',
    special_schedule: 'specialSchedule',
    has_partner: 'hasPartner',
    partner_call_freq: 'partnerCallFreq',
    // fields that are the same in both cases
    cleanliness: 'cleanliness',
    personality: 'personality',
    smoking: 'smoking',
    snoring: 'snoring',
  }
  const result: Record<string, any> = {}
  for (const [key, value] of Object.entries(data)) {
    if (key === 'room_id') {
      result['room_id'] = value
      continue
    }
    const camelKey = map[key] || key
    result[camelKey] = value
  }
  return result as unknown as FullPreferenceData
}

function toSnakeCase(data: FullPreferenceData) {
  const map: Record<string, string> = {
    sleepTime: 'sleep_time',
    wakeTime: 'wake_time',
    expectedSleepTime: 'expected_sleep_time',
    expectedWakeTime: 'expected_wake_time',
    weekendDiff: 'weekend_diff',
    alarmHabit: 'alarm_habit',
    napHabit: 'nap_habit',
    stayUpLate: 'stay_up_late',
    cleanLevel: 'clean_level',
    showerFreq: 'shower_freq',
    clothesWash: 'clothes_wash',
    trashDuty: 'trash_duty',
    mealRegularity: 'meal_regularity',
    strongFood: 'strong_food',
    deliveryFreq: 'delivery_freq',
    tempPreference: 'temp_preference',
    windowVentilation: 'window_ventilation',
    lightPreference: 'light_preference',
    acHabit: 'ac_habit',
    nightLight: 'night_light',
    noiseSensitivity: 'noise_sensitivity',
    useHeadphones: 'use_headphones',
    gameVideoSound: 'game_video_sound',
    videoCallTolerance: 'video_call_tolerance',
    videoCallFreq: 'video_call_freq',
    bringFriends: 'bring_friends',
    studyLocation: 'study_location',
    quietStudy: 'quiet_study',
    examBehavior: 'exam_behavior',
    remoteWork: 'remote_work',
    roomTime: 'room_time',
    itemSharing: 'item_sharing',
    borrowTolerance: 'borrow_tolerance',
    eatNearDesk: 'eat_near_desk',
    publicSpace: 'public_space',
    conflictResolution: 'conflict_resolution',
    covenantWillingness: 'covenant_willingness',
    dutySystem: 'duty_system',
    specialSchedule: 'special_schedule',
    hasPartner: 'has_partner',
    partnerCallFreq: 'partner_call_freq',
  }
  const result: Record<string, any> = { room_id: data.room_id }
  for (const [key, value] of Object.entries(data)) {
    if (key === 'room_id') continue
    const snakeKey = map[key] || key
    result[snakeKey] = value
  }
  return result
}

export const preferenceService = {
  submitExplicitPreference: async (data: ExplicitPreferenceRequest): Promise<PreferenceSaveResponse> => {
    const response = await apiClient.post('/api/v1/preferences/explicit', data)
    return response.data.data
  },

  submitFullPreference: async (data: FullPreferenceData) => {
    const response = await apiClient.post('/api/v1/preferences/full', toSnakeCase(data))
    return response.data.data
  },

  getMyPreference: async (): Promise<FullPreferenceData | null> => {
    const response = await apiClient.get('/api/v1/preferences/my')
    const raw = response.data.data
    if (!raw || (typeof raw === 'object' && Object.keys(raw).length === 0)) return null
    return fromSnakeCase(raw)
  },
}
