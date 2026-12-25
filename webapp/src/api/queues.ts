import { api, getStoredAccessToken } from './client';
import { guestHeaders, guestTokenIds, saveGuestToken } from './guestTokens';
import type {
  ApiResponse,
  JoinedTokenOut,
  PaginatedResponse,
  QueueStateOut,
  QueueTokenOut,
} from './types';

export interface JoinQueuePayload {
  service_id: string;
  customer_name?: string;
  customer_phone?: string;
}

export interface WalkInPayload {
  service_id: string;
  customer_name: string;
  customer_phone?: string;
}

export interface ListQueueEntriesParams {
  status?: string;
  search?: string;
  page?: number;
  limit?: number;
}

export const queuesApi = {
  // Customer endpoints
  getSalonQueue: async (salonId: string): Promise<QueueStateOut> => {
    const res = await api.get<ApiResponse<QueueStateOut>>(
      `/queues/salon/${salonId}`
    );
    return res.data;
  },

  joinQueue: async (
    salonId: string,
    payload: JoinQueuePayload
  ): Promise<QueueTokenOut> => {
    const res = await api.post<ApiResponse<JoinedTokenOut>>(
      `/queues/join/${salonId}`,
      payload
    );
    if (res.data.guest_key) saveGuestToken(res.data.id, res.data.guest_key);
    return res.data;
  },

  getMyQueue: async (): Promise<QueueTokenOut[]> => {
    const [account, guest] = await Promise.all([
      getStoredAccessToken()
        ? api.get<ApiResponse<QueueTokenOut[]>>('/queues/my-queue').then((res) => res.data)
        : [],
      Promise.all(
        guestTokenIds().map((id) => queuesApi.getTokenDetails(id).catch(() => null))
      ),
    ]);
    const active = guest.filter(
      (t): t is QueueTokenOut => t !== null && ['WAITING', 'CALLED', 'SERVING'].includes(t.status)
    );
    return [...account, ...active];
  },

  getTokenDetails: async (entryId: string): Promise<QueueTokenOut> => {
    const res = await api.get<ApiResponse<QueueTokenOut>>(
      `/queues/token/${entryId}`,
      undefined,
      { headers: guestHeaders(entryId) }
    );
    return res.data;
  },

  cancelToken: async (entryId: string): Promise<QueueTokenOut> => {
    const res = await api.patch<ApiResponse<QueueTokenOut>>(
      `/queues/${entryId}/cancel`,
      undefined,
      { headers: guestHeaders(entryId) }
    );
    return res.data;
  },

  // Staff & Admin Queue endpoints
  getStaffDashboard: async (salonId: string): Promise<QueueStateOut> => {
    const res = await api.get<ApiResponse<QueueStateOut>>(
      `/admin/queues/${salonId}/`
    );
    return res.data;
  },

  listQueueEntries: async (
    salonId: string,
    params?: ListQueueEntriesParams
  ): Promise<PaginatedResponse<QueueTokenOut>> => {
    const res = await api.get<ApiResponse<PaginatedResponse<QueueTokenOut>>>(
      `/admin/queues/${salonId}/entries`,
      params
    );
    return res.data;
  },

  listJoinTimes: async (salonId: string): Promise<string[]> => {
    const res = await api.get<ApiResponse<string[]>>(`/admin/queues/${salonId}/join-times`);
    return res.data;
  },

  callNext: async (salonId: string): Promise<QueueTokenOut> => {
    const res = await api.post<ApiResponse<QueueTokenOut>>(
      `/admin/queues/${salonId}/call-next`
    );
    return res.data;
  },

  startService: async (
    salonId: string,
    entryId: string
  ): Promise<QueueTokenOut> => {
    const res = await api.patch<ApiResponse<QueueTokenOut>>(
      `/admin/queues/${salonId}/${entryId}/start`
    );
    return res.data;
  },

  completeService: async (
    salonId: string,
    entryId: string
  ): Promise<QueueTokenOut> => {
    const res = await api.patch<ApiResponse<QueueTokenOut>>(
      `/admin/queues/${salonId}/${entryId}/complete`
    );
    return res.data;
  },

  skipToken: async (
    salonId: string,
    entryId: string
  ): Promise<QueueTokenOut> => {
    const res = await api.patch<ApiResponse<QueueTokenOut>>(
      `/admin/queues/${salonId}/${entryId}/skip`
    );
    return res.data;
  },

  addWalkIn: async (
    salonId: string,
    payload: WalkInPayload
  ): Promise<QueueTokenOut> => {
    const res = await api.post<ApiResponse<QueueTokenOut>>(
      `/admin/queues/${salonId}/walk-in`,
      payload
    );
    return res.data;
  },
};
