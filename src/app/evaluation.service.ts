import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { AssessorCatalog, Evaluation, EvaluationInput, EvaluationSaveError, ValidationErrors } from './models';

@Injectable({ providedIn: 'root' })
export class EvaluationService {
  private readonly http = inject(HttpClient);
  private readonly catalog = signal<AssessorCatalog | null>(null);
  private readonly catalogError = signal('');
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly error = signal('');
  readonly saveErrors = signal<ValidationErrors>({});
  readonly exercise = computed(() => this.catalog()?.exercise ?? { id: '', name: '', dayCount: 1, currentDay: 1 });
  readonly days = computed(() => {
    const exercise = this.exercise();
    return Array.from({ length: Math.max(exercise.dayCount || 1, 1) }, (_, i) => i + 1);
  });
  readonly teams = computed(() => this.catalog()?.teams ?? []);
  readonly coreTasks = computed(() => this.catalog()?.coreTasks ?? []);
  readonly measures = computed(() => this.catalog()?.measures ?? []);
  readonly playCards = computed(() => this.catalog()?.playCards ?? []);
  readonly evaluations = computed(() => this.catalog()?.evaluations ?? []);

  async loadCatalog(): Promise<void> {
    if (this.loading()) {
      return;
    }
    this.loading.set(true);
    this.catalogError.set('');
    try {
      const data = await firstValueFrom(this.http.get<AssessorCatalog>('/api/assessor/catalog'));
      this.catalog.set(data);
    } catch {
      this.catalogError.set('Unable to load assessor catalog.');
    } finally {
      this.loading.set(false);
    }
  }

  readonly loadError = computed(() => this.catalogError());

  clearLoadError() {
    this.catalogError.set('');
  }

  find(teamId: string, measureId: string, playCardId: string, day?: number): Evaluation | undefined {
    return this.evaluations().find(e =>
      e.teamId === teamId &&
      e.measureId === measureId &&
      e.playCardId === playCardId &&
      (day == null || e.day === day)
    );
  }

  clearSaveErrors() {
    this.saveErrors.set({});
  }

  async save(input: EvaluationInput): Promise<Evaluation> {
    this.saving.set(true);
    this.error.set('');
    this.saveErrors.set({});
    try {
      const result = await firstValueFrom(this.http.put<Evaluation>(`/api/teams/${input.teamId}/evaluations/${input.measureId}?playCardId=${encodeURIComponent(input.playCardId)}`, {
        day: input.day,
        rating: input.rating,
        comment: input.comment,
      }));
      this.catalog.update(current => {
        if (!current) return current;
        const previous = current.evaluations.find(e =>
          e.teamId === result.teamId &&
          e.measureId === result.measureId &&
          e.playCardId === result.playCardId &&
          e.day === result.day
        );
        return {
          ...current,
          evaluations: previous
            ? current.evaluations.map(e => e.id === previous.id ? result : e)
            : [result, ...current.evaluations],
        };
      });
      return result;
    } catch (error: any) {
      const message = error?.error?.message || 'Unable to save evaluation.';
      const fieldErrors = (error?.error?.errors || {}) as ValidationErrors;
      this.error.set(message);
      this.saveErrors.set(fieldErrors);
      throw new EvaluationSaveError(message, fieldErrors);
    } finally {
      this.saving.set(false);
    }
  }
}
