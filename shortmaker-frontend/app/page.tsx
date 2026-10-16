"use client";

import { useEffect, useState, DragEvent } from "react";

const API_URL = "http://127.0.0.1:8000";
const SESSION_RESULT_KEY = "shortmaker-processing-result";

type DownloadableShort = {
  titre: string;
  fichier: string;
  score: number;
};

type ProcessingResult = {
  total_shorts_generated: number;
  shorts: DownloadableShort[];
  video_folder_name: string;
};

const PROCESSING_STEPS = [
  "Extraction audio...",
  "Transcription Whisper (Groq) en cours...",
  "Analyse par Google Gemini IA...",
  "Découpage des shorts avec FFmpeg...",
];

declare global {
  interface Window {
    showDirectoryPicker?: () => Promise<FileSystemDirectoryHandle>;
  }
}

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [processingStep, setProcessingStep] = useState(0);
  const [result, setResult] = useState<ProcessingResult | null>(null);
  const [selectedShort, setSelectedShort] = useState<DownloadableShort | null>(null);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState(false);
  const [sessionLoaded, setSessionLoaded] = useState(false);

  useEffect(() => {
    const savedResult = sessionStorage.getItem(SESSION_RESULT_KEY);
    if (savedResult) {
      try {
        const parsedResult = JSON.parse(savedResult) as ProcessingResult;
        setResult(parsedResult);
        setSelectedShort(parsedResult.shorts[0] ?? null);
      } catch {
        sessionStorage.removeItem(SESSION_RESULT_KEY);
      }
    }
    setSessionLoaded(true);
  }, []);

  useEffect(() => {
    if (!sessionLoaded) return;

    if (result) {
      sessionStorage.setItem(SESSION_RESULT_KEY, JSON.stringify(result));
    } else {
      sessionStorage.removeItem(SESSION_RESULT_KEY);
    }
  }, [result, sessionLoaded]);

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const droppedFile = e.dataTransfer.files[0];
      if (droppedFile.name.endsWith('.mp4')) {
        setFile(droppedFile);
        setError("");
      } else {
        setError("Veuillez importer uniquement un fichier .mp4");
      }
    }
  };

  const handleProcessVideo = async () => {
    if (!file) return;
    
    setLoading(true);
    setProcessingStep(1);
    setError("");
    setResult(null);
    setSelectedShort(null);

    const formData = new FormData();
    formData.append("file", file);
    const stepTimer = window.setInterval(() => {
      setProcessingStep((currentStep) =>
        currentStep < PROCESSING_STEPS.length ? currentStep + 1 : currentStep,
      );
    }, 5000);

    try {
      const response = await fetch("http://127.0.0.1:8000/process-podcast/", {
        method: "POST",
        body: formData, // FormData configure automatiquement les headers multipart
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Erreur lors du traitement");
      }

      const data = await response.json();
      setProcessingStep(PROCESSING_STEPS.length);
      setResult(data);
      if (data.shorts?.length > 0) {
        setSelectedShort(data.shorts[0]);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      window.clearInterval(stepTimer);
      setLoading(false);
      setProcessingStep(0);
    }
  };

  const handleDownloadAll = async () => {
    if (!result) return;

    if (!window.showDirectoryPicker) {
      setError("Utilisez Google Chrome ou Microsoft Edge pour choisir un dossier de destination.");
      return;
    }

    setDownloading(true);
    setError("");

    try {
      const destination = await window.showDirectoryPicker();
      const videoDirectory = await destination.getDirectoryHandle(
        result.video_folder_name,
        { create: true },
      );

      for (const short of result.shorts) {
        const response = await fetch(`${API_URL}${short.fichier}`);
        if (!response.ok) {
          throw new Error(`Impossible de télécharger ${short.titre}`);
        }

        const fileName = decodeURIComponent(short.fichier.split("/").pop() || "short.mp4");
        const fileHandle = await videoDirectory.getFileHandle(fileName, { create: true });
        const writable = await fileHandle.createWritable();
        await writable.write(await response.blob());
        await writable.close();
      }
    } catch (err: any) {
      if (err.name !== "AbortError") {
        setError(err.message || "Impossible d'enregistrer les shorts.");
      }
    } finally {
      setDownloading(false);
    }
  };

  return (
    <main className="min-h-screen bg-gray-900 text-white p-10 font-sans">
      <div className="max-w-4xl mx-auto">
        <h1 className="text-4xl font-bold mb-2 text-transparent bg-clip-text bg-gradient-to-r from-purple-400 to-pink-600">
          ShortMaker IA
        </h1>
        <p className="text-gray-400 mb-10">Glissez votre podcast pour générer des shorts automatiquement.</p>

        <div 
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`border-2 border-dashed rounded-xl p-12 text-center transition-all duration-300 mb-6 flex flex-col items-center justify-center min-h-[250px]
            ${isDragging ? "border-purple-500 bg-purple-900/20" : "border-gray-600 bg-gray-800 hover:border-gray-500"}`}
        >
          {file ? (
            <div className="flex flex-col items-center">
              <span className="text-4xl mb-4">🎬</span>
              <p className="font-bold text-lg text-purple-400 mb-1">{file.name}</p>
              <p className="text-sm text-gray-400 mb-6">{(file.size / (1024 * 1024)).toFixed(2)} MB</p>
              <button
                onClick={handleProcessVideo}
                disabled={loading}
                className="cursor-pointer bg-purple-600 hover:bg-purple-700 disabled:bg-purple-900 disabled:cursor-not-allowed px-8 py-3 rounded-lg font-semibold transition-colors flex items-center gap-2 shadow-lg"
              >
                Lancer le découpage
              </button>
              {loading && (
                <div className="mt-6 w-full max-w-md rounded-lg border border-gray-700 bg-gray-900/60 p-4 text-left">
                  <p className="mb-3 text-sm font-semibold text-purple-300">
                    Progression du traitement
                  </p>
                  <ol className="space-y-2">
                    {PROCESSING_STEPS.map((step, index) => {
                      const stepNumber = index + 1;
                      const isActive = processingStep === stepNumber;
                      const isComplete = processingStep > stepNumber;

                      return (
                        <li
                          key={step}
                          className={`flex items-center gap-3 text-sm ${
                            isActive
                              ? "font-semibold text-white"
                              : isComplete
                                ? "text-green-400"
                                : "text-gray-500"
                          }`}
                        >
                          <span className="w-8 shrink-0 text-center">
                            {isComplete ? "✓" : `${stepNumber}/4`}
                          </span>
                          <span>{step}</span>
                        </li>
                      );
                    })}
                  </ol>
                </div>
              )}
            </div>
          ) : (
            <div className="pointer-events-none">
              <span className="text-5xl mb-4 block">📥</span>
              <p className="text-xl font-medium text-gray-300">Glissez-déposez votre vidéo ici</p>
              <p className="text-gray-500 mt-2">Fichiers MP4 uniquement</p>
            </div>
          )}
        </div>

        {error && <p className="text-red-400 text-sm text-center mb-6">{error}</p>}

        {result && (
          <div className="space-y-6">
            <div className="flex flex-col gap-4 border-b border-gray-700 pb-2 sm:flex-row sm:items-center sm:justify-between">
              <h2 className="text-2xl font-bold">
                {result.total_shorts_generated} Shorts Générés
              </h2>
              <button
                  type="button"
                  onClick={handleDownloadAll}
                  disabled={downloading}
                  className="inline-block cursor-pointer rounded-lg bg-green-600 px-4 py-2 text-center font-semibold transition-colors hover:bg-green-700 disabled:cursor-not-allowed"
                >
                  {downloading ? "Enregistrement..." : "Tout télécharger"}
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {result.shorts.map((short: any, idx: number) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setSelectedShort(short)}
                  className={`cursor-pointer text-left bg-gray-800 border p-5 rounded-xl transition-colors ${
                    selectedShort?.fichier === short.fichier
                      ? "border-purple-500 bg-purple-900/30"
                      : "border-gray-700 hover:border-purple-400"
                  }`}
                >
                  <h3 className="font-bold text-lg mb-2">{short.titre}</h3>
                  <div className="flex justify-between items-center text-sm text-gray-400">
                    <span>Viralité :</span>
                    <span className="font-bold text-white bg-gray-900 px-2 py-1 rounded">{short.score}/10</span>
                  </div>
                </button>
              ))}
            </div>
            {selectedShort && (
              <div className="bg-gray-800 border border-purple-500 rounded-xl p-5">
                <h3 className="font-bold text-xl mb-4">{selectedShort.titre}</h3>
                <video
                  key={selectedShort.fichier}
                  controls
                  playsInline
                  className="w-full aspect-video max-h-[600px] rounded-lg bg-black object-contain"
                  src={`${API_URL}${selectedShort.fichier}`}
                >
                  Votre navigateur ne peut pas lire cette vidéo.
                </video>
                <a
                  href={`${API_URL}${selectedShort.fichier}`}
                  download
                  className="inline-block mt-4 bg-purple-600 hover:bg-purple-700 px-4 py-2 rounded-lg"
                >
                  Télécharger le Short
                </a>
              </div>
            )}
          </div>
        )}
      </div>
    </main>
  );
}