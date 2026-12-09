import { Header } from "./site/header"
import { Closing, Hero, HowItWorks, Pricing, Questions, SameEnds, TryFree } from "./site/landing"
import { Footer } from "./site/sections"
import { SketchFilters } from "./site/sketch"

export default function App() {
  return (
    <>
      <SketchFilters />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-full focus:bg-pink focus:px-4 focus:py-2 focus:text-[#160a10]">Skip to content</a>
      <Header />
      <main id="main">
        <Hero />
        <HowItWorks />
        <SameEnds />
        <TryFree />
        <Pricing />
        <Questions />
        <Closing />
      </main>
      <Footer />
    </>
  )
}
