import { useTrailer } from './FilmMedia';
import { useEffect, useState } from 'react';
import { AudienceRating, Poster } from './components';
import type { Movie, Source } from './types';

const SLIDE_MS = 6500;

export function featuredMovies(movies: Movie[]): Movie[] {
  // Keep the popularity ordering, prioritize artwork suitable for a hero,
  // and never show multiple copies of the same film.
  const unique = [...new Map(movies.map(movie => [movie.id, movie])).values()];
  return [...unique.filter(movie => movie.backdrop_url), ...unique.filter(movie => !movie.backdrop_url)].slice(0, 6);
}

export function HeroCarousel({ movies, source, modalOpen, onOpen }: {
  movies: Movie[]; source: Source; modalOpen: boolean; onOpen: (id: number) => void;
}) {
  const [index, setIndex] = useState(() => Math.floor(Math.random() * Math.max(1, movies.length)));
  const [playing, setPlaying] = useState(() => !window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [hidden, setHidden] = useState(document.hidden);
  const count = movies.length;
  const activeIndex = count ? index % count : 0;
  const movie = movies[activeIndex];
  const trailer = useTrailer(movie,modalOpen,true);
  useEffect(() => { if (trailer.manual) setPlaying(false); }, [trailer.manual]);
  const rotating = playing && !hovered && !focused && !hidden && !modalOpen && count > 1;

  useEffect(() => {
    const onVisibility = () => setHidden(document.hidden);
    document.addEventListener('visibilitychange', onVisibility);
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onMotion = () => { if (motion.matches) setPlaying(false); };
    motion.addEventListener('change', onMotion);
    return () => { document.removeEventListener('visibilitychange', onVisibility); motion.removeEventListener('change', onMotion); };
  }, []);

  useEffect(() => {
    if (!rotating) return;
    const timer = window.setTimeout(() => setIndex((activeIndex + 1) % count), trailer.show ? 30000 : SLIDE_MS);
    return () => window.clearTimeout(timer);
  }, [rotating, activeIndex, count, trailer.show]);

  if (!movie) return <section className="hero hero-empty"><div className="hero-content"><h1>Find your next film<span>.</span></h1><p>Explore movies by genre, title or the kind of story you love.</p></div></section>;

  function step(direction: number) { setIndex(i => (i % count + direction + count) % count); }

  return <section className={`hero hero-carousel${trailer.show?' with-trailer':''}${count > 1 ? ' has-slides' : ''}`} aria-label="Featured movies" aria-roledescription="carousel"
    onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
    onFocusCapture={() => setFocused(true)} onBlurCapture={event => { if (!event.currentTarget.contains(event.relatedTarget as Node)) setFocused(false); }}>
    <div className="hero-cover">
      {movie.backdrop_url && <div className="hero-backdrop" key={`backdrop-${movie.id}`} aria-hidden="true" style={{backgroundImage:trailer.show ? `url("${movie.backdrop_url}")` : `linear-gradient(90deg,#101116f7 0%,#101116b0 45%,#10111612 100%),linear-gradient(0deg,#101116 0%,transparent 40%),url("${movie.backdrop_url}")`}}/>}
      {trailer.player}
      {!trailer.show && !movie.backdrop_url && <div className="hero-art" key={movie.id}><Poster movie={movie}/></div>}
    </div>
    <div className="hero-content" aria-live={rotating ? 'off' : 'polite'} aria-atomic="true">
      <div className="hero-caption">
        <div className="hero-label">{source === 'demo' ? 'Featured demo' : 'Featured movie'}</div>
        <h1>{movie.title}</h1>
        <div className="hero-meta">{[movie.release_year, ...movie.genres].filter(Boolean).join(' · ')}</div>
        <AudienceRating movie={movie}/>
        <p className="hero-overview">{movie.overview || 'Explore the movie and discover related films.'}</p>
      </div>
      <div className="hero-commands">
        <button className="primary" onClick={() => onOpen(movie.id)}>Explore film <span aria-hidden="true">›</span></button>
        {trailer.controls}
      </div>
    </div>
    {count > 1 && <div className="hero-controls">
      <div className="hero-indicators" aria-label="Choose featured film">
        {movies.map((film, i) => <button key={film.id} className={i === activeIndex ? 'current' : ''} aria-label={`Show ${film.title}`} aria-current={i === activeIndex ? 'true' : undefined} onClick={() => setIndex(i)}><span/></button>)}
      </div>
      <div className="hero-transport">
        <span className="hero-count">{activeIndex + 1} / {count}</span>
        <button aria-label="Previous featured movie" onClick={() => step(-1)}>‹</button>
        <button aria-label={playing ? 'Pause slideshow' : 'Play slideshow'} onClick={() => setPlaying(value => !value)}><span aria-hidden="true" className={playing?'pause-icon':'play-icon'}/></button>
        <button aria-label="Next featured movie" onClick={() => step(1)}>›</button>
      </div>
    </div>}
  </section>;
}
