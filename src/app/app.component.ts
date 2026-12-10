import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { EvaluationService } from './evaluation.service';

@Component({
  selector: 'app-root', standalone: true,
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  template: `
    <header class="topbar"><a class="brand" routerLink="/">MATT <small>Assessor Prototype</small></a>
      <nav aria-label="Main navigation">
        <a routerLink="/" routerLinkActive="active" [routerLinkActiveOptions]="{exact:true}">Home</a>
        <a routerLink="/assess" routerLinkActive="active">Evaluations</a>
        <a routerLink="/wheel" routerLinkActive="active">Assessment Wheel</a>
      </nav>
      <span class="event-pill">{{ eventLabel() }}</span>
      <button type="button" class="theme-toggle" (click)="toggleTheme()" [attr.aria-pressed]="dark()">{{ dark() ? 'Light mode' : 'Dark mode' }}</button>
    </header>
    <main class="container"><router-outlet /></main>
    <footer>Training prototype · Approved sample data only · Assessor workflow connected to Flask API</footer>
  `
})
export class AppComponent {
  readonly api = inject(EvaluationService);
  readonly dark = signal(document.documentElement.getAttribute('data-theme') === 'dark');
  readonly eventLabel = computed(() => {
    const exercise = this.api.exercise();
    return exercise.name ? `${exercise.name} · Day ${exercise.currentDay}` : 'Loading exercise…';
  });

  toggleTheme() {
    const next = this.dark() ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try { localStorage.setItem('matt-theme', next); } catch { }
    this.dark.set(next === 'dark');
  }
}
