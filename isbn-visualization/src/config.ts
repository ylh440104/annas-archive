import { MinimalGoogleBooksItem } from "./components/Controls";
import { RuntimeConfiguration } from "./lib/RuntimeConfiguration";
import { IsbnStrWithChecksum } from "./lib/util";

export interface DatasetOption {
  id: string;
  name: string;
  description?: string;
  runtimeConfig?: Partial<RuntimeConfiguration>;
  colorSchemeMeaning?: ColorSchemeMeaning | null;
}
export interface ColorSchemeMeaning {
  title: string;
  markers: { value: number; label: string }[];
}
export const defaultColorSchemeMeaning = {
  title: "Books",
  markers: [
    { value: 0, label: "0%" },
    { value: 0.5, label: "50% allocated" },
    { value: 1, label: "100%" },
  ],
};
export default {
  bookshelfColor: [0.5, 0.1, 0.1, 1.0],
  bookshelfColorHex: "#7f1a1a",
  datasetOptions: [
    {
      id: "all",
      name: "All Known Books",
      description: "Books in various sources",
    },
    {
      id: "publication_date",
      name: "Publication Date",
      description: "Shows the publication year of books",
      runtimeConfig: {
        shaderGlow: 4,
        colorGradient: 2,
      },
      colorSchemeMeaning: {
        title: "Publication year",
        markers: [
          { value: 0, label: "≤1985" },
          { value: 0.25, label: "" },
          // { value: (2000 - 1985) / (2025 - 1985), label: "2000" },
          { value: 0.5, label: String((2025 + 1985) / 2) },
          { value: 0.75, label: "" },
          { value: 1, label: "2025" },
        ],
      },
    },
    {
      id: "all-md5",
      name: "All ISBNs (red), md5s (green)",
      description:
        "Shows which proportion of books have at least one file in AA.",
      runtimeConfig: {
        colorGradient: 4,
      },
      colorSchemeMeaning: {
        title: "File Availability",
        markers: [
          { value: 0, label: "Missing" },
          { value: 0.5, label: "50% present" },
          { value: 1, label: "100%" },
        ],
      },
    },
    {
      id: "rarity",
      name: "Rarity data",
      description:
        "Shows which books are rare, based on how many libraries they are in.",
      colorSchemeMeaning: {
        title: "Rarity",
        markers: Array.from({ length: 21 }).map((_, i) => ({
          value: (i / 20.0) ** 2,
          label: { 0: "0 libraries", 10: "10", 20: "20+" }[i] ?? "",
        })),
      },
      runtimeConfig: {
        colorGradient: 4,
      },
    },
    {
      id: "publishers",
      name: "Publisher Ranges",
      description:
        "Assigns a random color to each unique publisher so the prefixes of each one are visible.",
      runtimeConfig: {
        publishersColorSchema: "hsl",
      },
      colorSchemeMeaning: null,
    },
    {
      id: "gbooks",
      name: "Google Books",
      description: "Books that are or were present in Google Books are white.",
    },
    { id: "md5", name: "Files in AA" },
    { id: "airitibooks", name: "“airitibooks:” prefix for aarecord_ids [airitibooks]" },
    { id: "bloomsbury", name: "“bloomsbury:” prefix for aarecord_ids [bloomsbury]" },
    { id: "cadal_ssno", name: "“cadal_ssno:” prefix for aarecord_ids [cadal_ssno]" },
    { id: "cerlalc", name: "“cerlalc:” prefix for aarecord_ids [cerlalc]" },
    { id: "chinese_architecture", name: "“chinese_architecture:” prefix for aarecord_ids [chinese_architecture]" },
    { id: "duxiu_dxid", name: "“duxiu_dxid:” prefix for aarecord_ids [zhizhen]" },
    { id: "duxiu_ssid", name: "“duxiu_ssid:” prefix for aarecord_ids [duxiu]" },
    { id: "edsebk", name: "“edsebk:” prefix for aarecord_ids [edsebk]" },
    { id: "goodreads", name: "“goodreads:” prefix for aarecord_ids [goodreads]" },
    { id: "hathi", name: "“hathi:” prefix for aarecord_ids [hathi]" },
    { id: "hentai", name: "“hentai:” prefix for aarecord_ids [hentai]" },
    { id: "huawen_library", name: "“huawen_library:” prefix for aarecord_ids [huawen_library]" },
    { id: "ia", name: "“ia:” prefix for aarecord_ids [ia]" },
    { id: "isbndb", name: "“isbndb:” prefix for aarecord_ids [isbndb]" },
    { id: "isbngrp", name: "“isbngrp:” prefix for aarecord_ids [isbngrp]" },
    { id: "kulturpass", name: "“kulturpass:” prefix for aarecord_ids [kulturpass]" },
    { id: "libby", name: "“libby:” prefix for aarecord_ids [libby]" },
    { id: "motw", name: "“motw:” prefix for aarecord_ids [motw]" },
    { id: "nexusstc", name: "“nexusstc:” prefix for aarecord_ids [nexusstc]" },
    { id: "oclc", name: "“oclc:” prefix for aarecord_ids [oclc]" },
    { id: "oclc_library", name: "“oclc_library:” prefix for aarecord_ids [oclc_library]" },
    { id: "ol", name: "“ol:” prefix for aarecord_ids [ol]" },
    { id: "ptpress", name: "“ptpress:” prefix for aarecord_ids [ptpress]" },
    { id: "rgb", name: "“rgb:” prefix for aarecord_ids [rgb]" },
    { id: "sciencereading", name: "“sciencereading:” prefix for aarecord_ids [sciencereading]" },
    { id: "shukui", name: "“shukui:” prefix for aarecord_ids [shukui]" },
    { id: "sklib", name: "“sklib:” prefix for aarecord_ids [sklib]" },
    { id: "trantor", name: "“trantor:” prefix for aarecord_ids [trantor]" },
    { id: "twlibrary", name: "“twlibrary:” prefix for aarecord_ids [twlibrary]" },
    { id: "wanfang", name: "“wanfang:” prefix for aarecord_ids [wanfang]" },
    { id: "zjjd", name: "“zjjd:” prefix for aarecord_ids [zjjd]" },
  ] as DatasetOption[],
  exampleBooks: [
    {
      id: "gatsby",
      volumeInfo: {
        title: "The Great Gatsby",
        authors: ["F. Scott Fitzgerald"],
        industryIdentifiers: [
          {
            type: "ISBN_13",
            identifier: "9780743273565" as IsbnStrWithChecksum,
          },
        ],
      },
    },
    {
      id: "ctacher",
      volumeInfo: {
        title: "The Catcher in the Rye",
        authors: ["J.D. Salinger"],
        industryIdentifiers: [
          {
            type: "ISBN_13",
            identifier: "9780316769488" as IsbnStrWithChecksum,
          },
        ],
      },
    },
    {
      id: "got",
      volumeInfo: {
        title: "A Game of Thrones",
        authors: ["George R. R. Martin"],
        industryIdentifiers: [
          {
            type: "ISBN_13",
            identifier: "9780553381689" as IsbnStrWithChecksum,
          },
        ],
      },
    },
    {
      id: "hp1",
      volumeInfo: {
        title: "Harry Potter and the Philosopher's Stone",
        authors: ["J.K. Rowling"],
        industryIdentifiers: [
          {
            type: "ISBN_13",
            identifier: "9780590353427" as IsbnStrWithChecksum,
          },
        ],
      },
    },
  ] as MinimalGoogleBooksItem[],
  externalSearchEngines: [
    { name: "Anna’s Archive Metadata", url: "/search?index=meta&q=%s" },
    {
      name: "Google Books",
      url: "https://books.google.com/books?vid=ISBN%s", //"https://www.google.com/search?udm=36&q=isbn%3A%s",
    },
    { name: "Worldcat", url: "https://worldcat.org/isbn/%s" },
  ],
  jsonCompression: "",
};
