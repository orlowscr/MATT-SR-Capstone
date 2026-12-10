import { CommonModule } from '@angular/common';
import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { EvaluationService } from './evaluation.service';

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [CommonModule, RouterLink],
  template: `
  <section class="hero">
    <span class="eyebrow">SENIOR DESIGN · LIVE API WORKSPACE</span>
    <h1>{{ exerciseTitle() }}</h1>
    <p>Assessor-focused workspace for recording exercise evaluations, reviewing live team performance, and navigating task measures.</p>
    <div class="actions">
      <a class="button primary" routerLink="/assess">Open Evaluations</a>
      <a class="button outline" routerLink="/wheel">Explore Assessment Wheel</a>
    </div>
  </section>

  <div class="panel empty" *ngIf="api.loading()">Loading exercise overview…</div>
  <div class="panel empty" *ngIf="!api.loading() && api.loadError()">{{ api.loadError() }}</div>

  <div class="cards" *ngIf="!api.loading() && !api.loadError()">
    <article class="panel">
      <span class="eyebrow">EXERCISE</span>
      <h2>{{ api.exercise().name }}</h2>
      <p>Current day: <strong>Day {{ api.exercise().currentDay }}</strong> of {{ api.exercise().dayCount }}</p>
      <p>Authorized teams in scope: <strong>{{ api.teams().length }}</strong></p>
    </article>

    <article class="panel">
      <span class="eyebrow">EVALUATION COVERAGE</span>
      <h2>{{ completedEvaluations() }} saved evaluations</h2>
      <p>{{ assessedMeasures() }} measures currently have a saved rating other than Not assessed.</p>
      <p>{{ unassessedMeasures() }} measure records remain unassessed in the current catalog snapshot.</p>
    </article>

    <article class="panel">
      <span class="eyebrow">CATALOG</span>
      <h2>{{ api.playCards().length }} play cards</h2>
      <p>{{ api.coreTasks().length }} core tasks · {{ api.measures().length }} assessable measures</p>
      <p>Live data now comes from the Flask assessor catalog API.</p>
    </article>
  </div>

  <div class="cards" *ngIf="!api.loading() && !api.loadError()">
    <article class="panel">
      <span class="eyebrow">WORKFLOW 01</span>
      <h2>Quick evaluation entry</h2>
      <p>Filter by team, day, and play card. Record ratings and comments with backend validation feedback.</p>
    </article>
    <article class="panel">
      <span class="eyebrow">WORKFLOW 02</span>
      <h2>Interactive wheel</h2>
      <p>Browse core tasks, drill into measures, and see saved status colors for the selected team.</p>
    </article>
    <article class="panel">
      <span class="eyebrow">WORKFLOW 03</span>
      <h2>Live catalog-backed models</h2>
      <p>Shared TypeScript models now reflect the real Flask API contract rather than only mock data.</p>
    </article>
  </div>
`})
export class HomeComponent {
  readonly api = inject(EvaluationService);
  readonly completedEvaluations = computed(() => this.api.evaluations().length);
  readonly assessedMeasures = computed(() => this.api.evaluations().filter(item => item.rating !== 'NOT_ASSESSED').length);
  readonly unassessedMeasures = computed(() => this.api.evaluations().filter(item => item.rating === 'NOT_ASSESSED').length);
  readonly exerciseTitle = computed(() => this.api.exercise().name || 'Mission Assessment Tracking Tool');

  constructor() {
    if (!this.api.teams().length && !this.api.loading()) {
      void this.api.loadCatalog();
    }
  }
}
