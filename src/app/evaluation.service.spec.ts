import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { EvaluationService } from './evaluation.service';
import { AssessorCatalog, EvaluationSaveError } from './models';

const catalogFixture: AssessorCatalog = {
  exercise: { id: '1', name: 'Capstone Course', dayCount: 2, currentDay: 2 },
  me: { username: 'student1', role: 'ASSESSOR' },
  teams: [{ id: '1', name: 'CAPSTONE_COURSE' }],
  coreTasks: [{ id: '1', name: 'Core Task 1', tasks: [{ id: '7', code: 'CT1.1', title: 'Identify', coreTaskId: '1' }] }],
  measures: [{ id: '35', code: 'CT1.1.P1', title: 'Create inventory', guidance: 'Check inventory', taskId: '7' }],
  playCards: [{ id: 'pc-b', title: 'Play Card B', day: 2, measureIds: ['35'] }],
  evaluations: [],
};

describe('EvaluationService', () => {
  let service: EvaluationService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), EvaluationService],
    });
    service = TestBed.inject(EvaluationService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('loads the assessor catalog into signals', async () => {
    const promise = service.loadCatalog();

    const req = httpMock.expectOne('/api/assessor/catalog');
    expect(req.request.method).toBe('GET');
    req.flush(catalogFixture);

    await promise;

    expect(service.exercise().name).toBe('Capstone Course');
    expect(service.teams()).toEqual([{ id: '1', name: 'CAPSTONE_COURSE' }]);
    expect(service.playCards()[0].id).toBe('pc-b');
    expect(service.loadError()).toBe('');
    expect(service.error()).toBe('');
  });

  it('saves an evaluation and updates the cached catalog', async () => {
    const loadPromise = service.loadCatalog();
    httpMock.expectOne('/api/assessor/catalog').flush(catalogFixture);
    await loadPromise;

    const savePromise = service.save({
      teamId: '1',
      measureId: '35',
      playCardId: 'pc-b',
      day: 2,
      rating: 'YELLOW',
      comment: 'Access review underway.',
    });

    const req = httpMock.expectOne('/api/teams/1/evaluations/35?playCardId=pc-b');
    expect(req.request.method).toBe('PUT');
    expect(req.request.body).toEqual({
      day: 2,
      rating: 'YELLOW',
      comment: 'Access review underway.',
    });
    req.flush({
      id: '999',
      teamId: '1',
      measureId: '35',
      playCardId: 'pc-b',
      day: 2,
      rating: 'YELLOW',
      comment: 'Access review underway.',
      updatedAt: '2026-12-10T01:00:00.000Z',
    });

    const saved = await savePromise;

    expect(saved.id).toBe('999');
    expect(service.find('1', '35', 'pc-b', 2)?.rating).toBe('YELLOW');
    expect(service.saveErrors()).toEqual({});
  });

  it('captures backend validation errors on save', async () => {
    const loadPromise = service.loadCatalog();
    httpMock.expectOne('/api/assessor/catalog').flush(catalogFixture);
    await loadPromise;

    const savePromise = service.save({
      teamId: '1',
      measureId: '35',
      playCardId: 'pc-b',
      day: 0,
      rating: 'GREEN',
      comment: 'bad payload',
    });

    const req = httpMock.expectOne('/api/teams/1/evaluations/35?playCardId=pc-b');
    req.flush({
      message: 'Invalid evaluation payload',
      errors: { day: 'Must be greater than or equal to 1' },
    }, { status: 400, statusText: 'BAD REQUEST' });

    await expectAsync(savePromise).toBeRejectedWith(jasmine.any(EvaluationSaveError));
    expect(service.error()).toBe('Invalid evaluation payload');
    expect(service.saveErrors()).toEqual({ day: 'Must be greater than or equal to 1' });
  });

  it('tracks load failures separately from save errors', async () => {
    const promise = service.loadCatalog();

    const req = httpMock.expectOne('/api/assessor/catalog');
    req.flush({}, { status: 500, statusText: 'SERVER ERROR' });

    await promise;

    expect(service.loadError()).toBe('Unable to load assessor catalog.');
    expect(service.error()).toBe('');
    expect(service.saveErrors()).toEqual({});
  });
});
