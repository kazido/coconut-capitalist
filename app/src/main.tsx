import { render } from "preact";
import { App } from "./App";
import "./theme/fonts";
import "./theme/tokens.css";
import "./styles.css";

render(<App />, document.getElementById("app")!);
