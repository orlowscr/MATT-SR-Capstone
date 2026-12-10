export type Rating = 'NOT_ASSESSED' | 'GREEN' | 'YELLOW' | 'RED';
export type Role = 'ASSESSOR' | 'ASSESSMENT_LEAD' | 'ADMIN';
export interface Exercise { id: string; name: string; dayCount: number; currentDay: number; }
export interface Team { id: string; name: string; }
export interface Measure { id: string; code: string; title: string; guidance: string; taskId: string | null; }
export interface Task { id: string; code: string; title: string; coreTaskId: string; }
export interface CoreTask { id: string; name: string; tasks: Task[]; }
export interface PlayCard { id: string; title: string; day: number; teamId?: string; measureIds: string[]; }
export interface Evaluation { id: string; teamId: string; measureId: string; playCardId: string; day: number; rating: Rating; comment: string; updatedAt: string | null; }
export interface AssessorCatalog { exercise: Exercise; me: { username: string; role: Role }; teams: Team[]; coreTasks: CoreTask[]; measures: Measure[]; playCards: PlayCard[]; evaluations: Evaluation[]; }
export interface ValidationErrors { rating?: string; day?: string; playCardId?: string; comment?: string; measureId?: string; }
export class EvaluationSaveError extends Error {
  constructor(message: string, public readonly errors: ValidationErrors = {}) {
    super(message);
    this.name = 'EvaluationSaveError';
  }
}
export type EvaluationInput = Pick<Evaluation, 'teamId' | 'measureId' | 'playCardId' | 'day' | 'rating' | 'comment'>;
