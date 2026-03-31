/**
 * React Query hooks for API endpoints.
 */

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import apiClient from './client';
import type {
  Finding,
  FindingWithDecision,
  FindingsListResponse,
  GroupedFindingsResponse,
  TriageDecisionRequest,
  BulkPreviewRequest,
  BulkPreviewResponse,
  BulkActionRequest,
  BulkActionResponse,
  CreateTicketRequest,
  CreateTicketResponse,
  ValidateTicketRequest,
  ValidateTicketResponse,
  LinkTicketRequest,
  LinkTicketResponse,
  StatsResponse,
  PreTriageStatsResponse,
  PreTriageSuggestion,
  RemediationRequest,
  RemediationResponse,
  FilterOptions,
  UserInfo,
  LoginResponse,
  RuleRecommendation,
  ApproveRuleRequest,
} from '../types';

// ===== Auth Hooks =====

export const useCurrentUser = () => {
  return useQuery<UserInfo>({
    queryKey: ['currentUser'],
    queryFn: async () => {
      const { data } = await apiClient.get('/auth/me');
      return data;
    },
    retry: false,
  });
};

export const useDevLogin = () => {
  return useMutation<LoginResponse, Error>({
    mutationFn: async () => {
      const { data } = await apiClient.post('/auth/dev-login');
      return data;
    },
    onSuccess: (data) => {
      localStorage.setItem('auth_token', data.access_token);
      localStorage.setItem('user', JSON.stringify(data.user));
    },
  });
};

export const useLogout = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await apiClient.post('/auth/logout');
    },
    onSuccess: () => {
      localStorage.removeItem('auth_token');
      localStorage.removeItem('user');
      queryClient.clear();
    },
  });
};

// ===== Findings Hooks =====

export const useFindings = (
  section: 'untriaged' | 'triaged',
  options?: {
    page?: number;
    grouped?: boolean;
    severity?: string;
    resource_type?: string;
    package_name?: string;
  }
) => {
  return useQuery<FindingsListResponse | GroupedFindingsResponse>({
    queryKey: ['findings', section, options],
    queryFn: async () => {
      const { data } = await apiClient.get('/findings/', {
        params: {
          section,
          page: options?.page || 1,
          grouped: options?.grouped || false,
          severity: options?.severity,
          resource_type: options?.resource_type,
          package_name: options?.package_name,
        },
      });
      return data;
    },
  });
};

export const useFinding = (findingId: string | undefined) => {
  return useQuery<FindingWithDecision>({
    queryKey: ['finding', findingId],
    queryFn: async () => {
      // Use query parameter to avoid issues with encoded slashes in path
      const { data } = await apiClient.get('/findings/by-id', {
        params: { finding_id: findingId },
      });
      return data;
    },
    enabled: !!findingId,
  });
};

export const useFilterOptions = () => {
  return useQuery<FilterOptions>({
    queryKey: ['filterOptions'],
    queryFn: async () => {
      const { data} = await apiClient.get('/findings/filter-options');
      return data;
    },
  });
};

export const useArchivedFindings = (page: number = 1) => {
  return useQuery<FindingsListResponse>({
    queryKey: ['archivedFindings', page],
    queryFn: async () => {
      const { data } = await apiClient.get('/findings/archived', {
        params: { page },
      });
      return data;
    },
  });
};

// ===== Triage Hooks =====

export const useNextFinding = (skip: boolean = false) => {
  return useQuery<Finding | null>({
    queryKey: ['nextFinding', skip],
    queryFn: async () => {
      const { data } = await apiClient.get('/triage/next-finding', {
        params: { skip },
      });
      return data;
    },
  });
};

export const useSubmitDecision = () => {
  const queryClient = useQueryClient();
  return useMutation<{ success: boolean; finding_id: string }, Error, TriageDecisionRequest>({
    mutationFn: async (decision) => {
      const { data } = await apiClient.post('/triage/submit-decision', decision);
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['nextFinding'] });
      queryClient.invalidateQueries({ queryKey: ['findings'] });
      queryClient.invalidateQueries({ queryKey: ['stats'] });
    },
  });
};

export const useBulkPreview = () => {
  return useMutation<BulkPreviewResponse, Error, BulkPreviewRequest>({
    mutationFn: async (request) => {
      const { data } = await apiClient.post('/triage/bulk-preview', request);
      return data;
    },
  });
};

export const useBulkAction = () => {
  const queryClient = useQueryClient();
  return useMutation<BulkActionResponse, Error, BulkActionRequest>({
    mutationFn: async (request) => {
      const { data } = await apiClient.post('/triage/bulk-action', request);
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['nextFinding'] });
      queryClient.invalidateQueries({ queryKey: ['findings'] });
      queryClient.invalidateQueries({ queryKey: ['stats'] });
    },
  });
};

export const usePreTriageSuggestion = (findingId: string | undefined) => {
  return useQuery<PreTriageSuggestion>({
    queryKey: ['preTriageSuggestion', findingId],
    queryFn: async () => {
      const { data } = await apiClient.get('/triage/suggestion', {
        params: { finding_id: findingId },
      });
      return data;
    },
    enabled: !!findingId,
  });
};

export const useSuggestRemediation = () => {
  return useMutation<RemediationResponse, Error, RemediationRequest>({
    mutationFn: async (request) => {
      const { data } = await apiClient.post('/triage/suggest-remediation', request);
      return data;
    },
  });
};

// ===== Ticket Hooks =====

export const useTicketConfiguration = () => {
  return useQuery<{ jira_configured: boolean }>({
    queryKey: ['ticketConfiguration'],
    queryFn: async () => {
      const { data } = await apiClient.get('/tickets/configured');
      return data;
    },
  });
};

export const useCreateTicket = () => {
  const queryClient = useQueryClient();
  return useMutation<CreateTicketResponse, Error, CreateTicketRequest>({
    mutationFn: async (request) => {
      const { data } = await apiClient.post('/tickets/create', request);
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['findings'] });
    },
  });
};

export const useValidateTicket = () => {
  return useMutation<ValidateTicketResponse, Error, ValidateTicketRequest>({
    mutationFn: async (request) => {
      const { data } = await apiClient.post('/tickets/validate', request);
      return data;
    },
  });
};

export const useLinkTicket = () => {
  const queryClient = useQueryClient();
  return useMutation<LinkTicketResponse, Error, LinkTicketRequest>({
    mutationFn: async (request) => {
      const { data } = await apiClient.post('/tickets/link', request);
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['findings'] });
    },
  });
};

export const useTicketStatus = (findingId: string | undefined) => {
  return useQuery<{ has_ticket: boolean; ticket_id?: string; ticket_url?: string }>({
    queryKey: ['ticketStatus', findingId],
    queryFn: async () => {
      // Use query parameter to avoid issues with encoded slashes in path
      const { data} = await apiClient.get('/tickets/status', {
        params: { finding_id: findingId },
      });
      return data;
    },
    enabled: !!findingId,
  });
};

// ===== Stats Hooks =====

export const useStats = () => {
  return useQuery<StatsResponse>({
    queryKey: ['stats'],
    queryFn: async () => {
      const { data } = await apiClient.get('/stats/');
      return data;
    },
  });
};

export const usePreTriageStats = () => {
  return useQuery<PreTriageStatsResponse>({
    queryKey: ['preTriageStats'],
    queryFn: async () => {
      const { data } = await apiClient.get('/stats/pre-triage');
      return data;
    },
  });
};

export const useExportTrainingData = () => {
  return useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.get('/stats/export-training-data');
      return data;
    },
  });
};

// ===== Rule Recommendation Hooks =====

export const useRuleRecommendations = () => {
  return useQuery<RuleRecommendation[]>({
    queryKey: ['ruleRecommendations'],
    queryFn: async () => {
      const { data } = await apiClient.get('/rules/recommendations');
      return data;
    },
  });
};

export const useApproveRule = () => {
  const queryClient = useQueryClient();

  return useMutation<void, Error, ApproveRuleRequest>({
    mutationFn: async (request) => {
      await apiClient.post('/rules/approve', request);
    },
    onSuccess: () => {
      // Invalidate recommendations to refresh the list
      queryClient.invalidateQueries({ queryKey: ['ruleRecommendations'] });
    },
  });
};
