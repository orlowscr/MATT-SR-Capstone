import { Component, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { EvaluationService } from './evaluation.service';
import { EvaluationSaveError, Measure, Rating } from './models';

@Component({
  selector: 'app-assessor',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
<section class="page-heading">
  <div>
    <span class="eyebrow">ASSESSOR WORKSPACE</span>
    <h1>Evaluations</h1>
    <p>Select a play card, rate measures, and record assessor observations.</p>
  </div>
  <div class="heading-actions">
    <a class="button outline" *ngIf="teamId()" [href]="reportUrl()" download
       title="Evaluated measures with comments for this team (CSV)">Download team report</a>
    <span class="tag">{{ api.loading() ? 'Loading…' : 'Live API' }}</span>
  </div>
</section>

<div class="panel empty" *ngIf="api.loading()">Loading assessor catalog…</div>
<div class="panel empty" *ngIf="!api.loading() && api.loadError()">{{ api.loadError() }}</div>

<ng-container *ngIf="!api.loading() && !loadFailed()">
  <div class="filters panel">
    <label>
      Team
      <select [ngModel]="teamId()" (ngModelChange)="changeTeam($event)">
        <option *ngFor="let t of api.teams()" [value]="t.id">{{ t.name }}</option>
      </select>
    </label>
    <label>
      Exercise day
      <select [ngModel]="day()" (ngModelChange)="changeDay(+$event)">
        <option *ngFor="let d of api.days()" [value]="d">Day {{ d }}</option>
      </select>
      <small class="muted error-text" *ngIf="api.saveErrors().day">{{ api.saveErrors().day }}</small>
    </label>
    <label>
      Play card
      <select [ngModel]="cardId()" (ngModelChange)="chooseCard($event)">
        <option *ngFor="let c of cards()" [value]="c.id">{{ c.title }}</option>
      </select>
      <small class="muted error-text" *ngIf="api.saveErrors().playCardId">{{ api.saveErrors().playCardId }}</small>
    </label>
  </div>

  <div class="work-grid">
    <section class="panel">
      <div class="section-header">
        <h2>Measures</h2>
        <span class="muted">{{ measures().length }} in this play card</span>
      </div>
      <div *ngIf="!measures().length" class="empty">No measures for this selection.</div>
      <div *ngIf="api.saveErrors().measureId" class="error-banner">{{ api.saveErrors().measureId }}</div>
      <button class="measure-row" *ngFor="let m of measures()" [class.selected]="selectedId() === m.id" (click)="selectMeasure(m.id)">
        <span>
          <strong>{{ m.code }}</strong>
          <small>{{ m.title }}</small>
          <small class="comment-preview" *ngIf="record(m.id)?.comment">“{{ record(m.id)?.comment }}”</small>
        </span>
        <span class="rating" [class]="record(m.id)?.rating || 'NOT_ASSESSED'">{{ ratingText(record(m.id)?.rating) }}</span>
      </button>
    </section>

    <section class="panel editor" *ngIf="selectedMeasure() as measure; else selectPrompt">
      <div class="section-header">
        <div>
          <span class="eyebrow">{{ measure.code }}</span>
          <h2>{{ measure.title }}</h2>
        </div>
      </div>
      <div class="guidance">
        <strong>Assessor guidance</strong>
        <p>{{ measure.guidance }}</p>
      </div>
      <div class="error-banner" *ngIf="hasSaveErrors()">
        <strong>{{ api.error() }}</strong>
      </div>
      <form (ngSubmit)="save()">
        <label>
          Rating
          <select name="rating" [(ngModel)]="rating" required (ngModelChange)="clearFieldError('rating')">
            <option value="NOT_ASSESSED">Not assessed</option>
            <option value="GREEN">Green — Complete</option>
            <option value="YELLOW">Yellow — Partial</option>
            <option value="RED">Red — Needs improvement</option>
          </select>
          <small class="muted error-text" *ngIf="api.saveErrors().rating">{{ api.saveErrors().rating }}</small>
        </label>
        <label>
          Assessor comment
          <textarea name="comment" [(ngModel)]="comment" rows="6" placeholder="Enter your evaluation observations..." (ngModelChange)="clearFieldError('comment')"></textarea>
          <small class="muted error-text" *ngIf="api.saveErrors().comment">{{ api.saveErrors().comment }}</small>
        </label>
        <button type="submit" class="button primary" [disabled]="api.saving() || !selectedMeasure() || !cardId()">{{ api.saving() ? 'Saving…' : 'Save evaluation' }}</button>
        <p class="success" role="status" *ngIf="notice()">{{ notice() }}</p>
      </form>
      <p class="muted tiny">Evaluations are now saved through the Flask API.</p>
    </section>

    <ng-template #selectPrompt>
      <section class="panel empty">Select a measure to begin.</section>
    </ng-template>
  </div>
</ng-container>
`,
})
export class AssessorComponent {
  readonly api = inject(EvaluationService);
  private readonly route = inject(ActivatedRoute);
  readonly teamId = signal('');
  readonly day = signal(1);
  readonly cardId = signal('');
  readonly selectedId = signal('');
  readonly notice = signal('');
  rating: Rating = 'NOT_ASSESSED';
  comment = '';

  readonly cards = computed(() => this.api.playCards().filter(c => c.day === this.day() && (!c.teamId || c.teamId === this.teamId())));
  readonly measures = computed(() => {
    const card = this.api.playCards().find(c => c.id === this.cardId());
    return this.api.measures().filter(m => card?.measureIds.includes(m.id));
  });
  readonly selectedMeasure = computed<Measure | undefined>(() => this.measures().find(m => m.id === this.selectedId()));
  readonly loadFailed = computed(() => !!this.api.loadError());
  readonly hasSaveErrors = computed(() => Object.keys(this.api.saveErrors()).length > 0);
  // Served by Flask (GET /api/report.csv); the dev proxy forwards /api, so the sign-in cookie goes with it.
  readonly reportUrl = computed(() => `/api/report.csv?team=${encodeURIComponent(this.teamId())}`);

  constructor() {
    void this.initialize();
  }

  private async initialize() {
    await this.api.loadCatalog();
    if (this.api.loadError()) {
      return;
    }
    const firstTeam = this.api.teams()[0]?.id || '';
    const currentDay = this.api.exercise().currentDay || 1;
    this.teamId.set(firstTeam);
    this.day.set(currentDay);
    this.applyRouteState();
    this.ensureValidSelection();
    this.loadRecord();
  }

  private applyRouteState() {
    const params = this.route.snapshot.queryParamMap;
    const measureId = params.get('measure');
    const team = params.get('team');
    if (team && this.api.teams().some(t => t.id === team)) {
      this.teamId.set(team);
    }
    if (measureId) {
      const card = this.api.playCards().find(c => c.measureIds.includes(measureId));
      if (card) {
        this.day.set(card.day);
        this.cardId.set(card.id);
        this.selectedId.set(measureId);
      }
    }
  }

  private ensureValidSelection() {
    if (!this.cards().some(card => card.id === this.cardId())) {
      this.cardId.set(this.cards()[0]?.id || '');
    }
    if (!this.measures().some(measure => measure.id === this.selectedId())) {
      this.selectedId.set(this.measures()[0]?.id || '');
    }
  }

  record(id: string) {
    return this.api.find(this.teamId(), id, this.cardId(), this.day());
  }

  ratingText(value?: Rating) {
    return ({ GREEN: 'Green', YELLOW: 'Yellow', RED: 'Red', NOT_ASSESSED: 'Not assessed' })[value || 'NOT_ASSESSED'];
  }

  clearFieldError(field: 'rating' | 'comment' | 'day' | 'playCardId' | 'measureId') {
    const next = { ...this.api.saveErrors() };
    delete next[field];
    this.api.saveErrors.set(next);
    if (!Object.keys(next).length) {
      this.api.error.set('');
    }
  }

  changeTeam(team: string) {
    this.teamId.set(team);
    this.api.clearSaveErrors();
    this.ensureValidSelection();
    this.loadRecord();
  }

  changeDay(day: number) {
    this.day.set(day);
    this.clearFieldError('day');
    this.ensureValidSelection();
    this.loadRecord();
  }

  chooseCard(id: string) {
    this.cardId.set(id);
    this.clearFieldError('playCardId');
    this.ensureValidSelection();
    this.loadRecord();
  }

  selectMeasure(id: string) {
    this.selectedId.set(id);
    this.clearFieldError('measureId');
    this.loadRecord();
  }

  loadRecord() {
    const selectedMeasureId = this.selectedId();
    const e = selectedMeasureId ? this.record(selectedMeasureId) : undefined;
    this.rating = e?.rating || 'NOT_ASSESSED';
    this.comment = e?.comment || '';
    this.notice.set('');
  }

  async save() {
    const selectedMeasure = this.selectedMeasure();
    if (!selectedMeasure || !this.cardId()) return;
    try {
      const e = await this.api.save({
        teamId: this.teamId(),
        measureId: this.selectedId(),
        playCardId: this.cardId(),
        day: this.day(),
        rating: this.rating,
        comment: this.comment.trim(),
      });
      this.notice.set(`Saved ${selectedMeasure.code} at ${new Date(e.updatedAt || new Date().toISOString()).toLocaleTimeString()}.`);
    } catch (error) {
      this.notice.set('');
      if (!(error instanceof EvaluationSaveError)) {
        this.api.error.set('Unable to save evaluation.');
      }
    }
  }
}
