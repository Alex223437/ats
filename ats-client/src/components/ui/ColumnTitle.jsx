import Hint from './Hint';

/** The title of a table column with an explanation; the mark stays next to its last word. */
const ColumnTitle = ({ children, hint }) => {
  const words = children.split(' ');
  const last = words.pop();
  return (
    <>
      {words.length > 0 && `${words.join(' ')} `}
      <span className="column-title__end">
        {last} <Hint>{hint}</Hint>
      </span>
    </>
  );
};

export default ColumnTitle;
